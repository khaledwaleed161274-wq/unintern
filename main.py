"""
main.py - FastAPI server and entry point.
Responsibility: wiring only (UI <-> API <-> agents) plus the continuous scout loop that searches for new
internships every config.SCOUT_INTERVAL_SECONDS (24 hours) inside the server process, no OS scheduler needed.
No AI logic lives here. State: one local profile in output/profile.json, statuses in output/tracking.json.
"""
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config, llm
from schemas import (CVInput, StudentProfile, Opportunity, EnrichedOpportunity, OpportunityRef, QuickStart,
                     SyncResult, TrackRequest, CompareRequest, ChatRequest, ChatReply)
from agents import (cv_builder_agent, cv_parser_agent, opportunity_classifier_agent, proximity_scorer_agent,
                    application_writer_agent, hub_chat_agent, apply_prep_agent, daily_scout_agent)

PROFILE_FILE = config.OUTPUT_DIR / "profile.json"
FIN_LABEL = {"paid_to_student": "Paid Stipend", "free": "Free", "student_pays_fee": "Fee Required", "unspecified": "Unspecified"}


# ---------- State ----------
def _read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except Exception:
        return default


STATE = {"profile": StudentProfile(**_read(PROFILE_FILE, {})), "opps": daily_scout_agent.load_opportunities(),
         "tracking": _read(config.TRACKING_FILE, {}), "class": {}}


def _save_profile(p: StudentProfile):
    STATE["profile"] = p
    PROFILE_FILE.write_text(p.model_dump_json(indent=2), encoding="utf-8")


def _reload():
    STATE["opps"] = daily_scout_agent.load_opportunities()


def _classify(o: Opportunity):
    if o.id not in STATE["class"]:                      # classify each opportunity once (cache)
        STATE["class"][o.id] = opportunity_classifier_agent.classify(o)
    return STATE["class"][o.id]


def _enriched() -> list[EnrichedOpportunity]:
    """Opportunity + classification + proximity + status. Never drops an opportunity (zero-exclusion)."""
    p = STATE["profile"]
    return [EnrichedOpportunity(**o.model_dump(), classification=_classify(o),
                                proximity=proximity_scorer_agent.score(p, o),
                                status=STATE["tracking"].get(o.id)) for o in STATE["opps"]]


def _find(opp_id: str) -> Opportunity:
    for o in STATE["opps"]:
        if o.id == opp_id:
            return o
    raise HTTPException(404, "Opportunity not found")


def _sync() -> SyncResult:
    res = daily_scout_agent.run_sync()
    _reload()
    return res


# ---------- Continuous scout loop (runs inside FastAPI's lifespan) ----------
SCOUT = {"running": False, "last_run": None, "last_error": None, "next_run": None, "failures": 0}


def _iso_in(seconds: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()


async def _scout_loop():
    """Search -> aggregate -> deduplicate -> save, then sleep until the next interval.
    Resilient by design: any error is recorded and retried with exponential backoff (capped),
    a restart does not trigger an extra sync if one already ran within the interval, and a failure
    never stops the loop or the server."""
    delay = daily_scout_agent.seconds_until_due()          # 0 on first launch, otherwise the time that remains
    while True:
        SCOUT["next_run"] = _iso_in(delay)
        await asyncio.sleep(delay)
        SCOUT["running"] = True
        try:
            res = await asyncio.to_thread(_sync)            # blocking network work stays off the event loop
            failed = res.via == "failed"
            SCOUT["last_error"] = ", ".join(res.errors[:3]) if failed else None
        except Exception as e:                              # CancelledError is not an Exception, so shutdown still works
            failed, SCOUT["last_error"] = True, type(e).__name__
        finally:
            SCOUT["running"] = False
            SCOUT["last_run"] = datetime.now(timezone.utc).isoformat()
        if failed:
            SCOUT["failures"] += 1
            delay = min(config.SCOUT_RETRY_SECONDS * 2 ** (SCOUT["failures"] - 1), config.SCOUT_RETRY_MAX_SECONDS)
        else:
            SCOUT["failures"], delay = 0, config.SCOUT_INTERVAL_SECONDS


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(_scout_loop()) if config.SCOUT_ENABLED else None
    yield
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="UniIntern Hub", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=config.BASE_DIR / "static"), name="static")


# ---------- Page and status ----------
@app.get("/")
def index():
    return FileResponse(config.BASE_DIR / "templates" / "index.html")


@app.get("/api/status")
def status():
    p = STATE["profile"]
    return {"llm_available": llm.is_available(), "provider": config.LLM_PROVIDER,
            "last_sync": daily_scout_agent.last_sync(), "total": len(STATE["opps"]),
            "has_cv": bool(p.cv_path), "profile": p, "fields": list(proximity_scorer_agent.FIELDS),
            "scout": {"enabled": config.SCOUT_ENABLED, "interval_seconds": config.SCOUT_INTERVAL_SECONDS,
                      "search_api": bool(config.SEARCH_API_KEY),      # only a flag, the key itself is never exposed
                      "queries": len(config.SCOUT_QUERIES), **SCOUT}}


@app.get("/api/opportunities", response_model=list[EnrichedOpportunity])
def opportunities():
    return _enriched()


@app.post("/api/sync", response_model=SyncResult)
def sync_now():
    return _sync()


# ---------- Quick Start (no CV needed) ----------
@app.post("/api/quickstart")
def quickstart(q: QuickStart):
    p = STATE["profile"].model_copy()
    p.interests = [q.field] if q.field in proximity_scorer_agent.FIELDS else []
    _save_profile(p)
    return {"profile": p}


# ---------- CV ----------
@app.post("/api/cv/build")
def build_cv(cv: CVInput):
    try:
        path, profile = cv_builder_agent.build_cv(cv)
    except Exception as e:
        raise HTTPException(500, f"Could not generate the PDF: {e}")
    profile.interests = STATE["profile"].interests      # the student does not re-enter their field
    _save_profile(profile)
    return {"profile": profile, "download_url": "/api/cv/download"}


@app.post("/api/cv/upload")
async def upload_cv(file: UploadFile = File(...)):
    raw, is_pdf = await file.read(), file.filename.lower().endswith(".pdf")
    try:
        text = cv_parser_agent.extract_text(raw) if is_pdf else raw.decode("utf-8", "ignore")
    except Exception:
        raise HTTPException(400, "Invalid file. Upload a text-based PDF or a .txt file.")
    profile = cv_parser_agent.parse_cv(text)
    profile.interests = STATE["profile"].interests
    if is_pdf:
        dest = config.OUTPUT_DIR / "uploaded_cv.pdf"
        dest.write_bytes(raw)
        profile.cv_path = str(dest)
    _save_profile(profile)
    return {"profile": profile}


@app.get("/api/cv/download")
def download_cv():
    p = STATE["profile"]
    if not p.cv_path:
        raise HTTPException(404, "No CV yet")
    return FileResponse(p.cv_path, media_type="application/pdf", filename="CV.pdf")


# ---------- Application Pack ----------
@app.post("/api/application")
def application(ref: OpportunityRef):
    o, p = _find(ref.opportunity_id), STATE["profile"]
    res = application_writer_agent.write_application(p, o)
    prep = apply_prep_agent.prepare(p, o, res.cover_letter, res.summary_suggestion)
    STATE["tracking"][o.id] = "Prepared" if STATE["tracking"].get(o.id) != "Applied" else "Applied"
    config.TRACKING_FILE.write_text(json.dumps(STATE["tracking"]), encoding="utf-8")
    return {"application": res, "prep": prep, "status": STATE["tracking"][o.id]}


# ---------- Lightweight Status ----------
@app.post("/api/track")
def track(req: TrackRequest):
    _find(req.opportunity_id)
    if req.status:
        STATE["tracking"][req.opportunity_id] = req.status
    else:
        STATE["tracking"].pop(req.opportunity_id, None)
    config.TRACKING_FILE.write_text(json.dumps(STATE["tracking"]), encoding="utf-8")
    return {"status": STATE["tracking"].get(req.opportunity_id)}


# ---------- Quick Compare ----------
@app.post("/api/compare")
def compare(req: CompareRequest):
    by_id = {e.id: e for e in _enriched()}
    rows = []
    for i in req.ids:
        e = by_id.get(i)
        if not e:
            raise HTTPException(404, f"Opportunity {i} not found")
        c = e.classification
        first = e.description.split(". ")[0][:140]
        rows.append({"id": e.id, "title": e.title, "company": e.company, "pay": FIN_LABEL[c.financial],
                     "mode": c.mode, "city": c.place or "-", "fit": e.proximity.badge, "highlight": first})
    return {"rows": rows}


# ---------- AI Copilot ----------
@app.post("/api/chat", response_model=ChatReply)
def chat(req: ChatRequest):
    enriched = _enriched()
    focus = next((e for e in enriched if e.id == req.opportunity_id), None)
    return hub_chat_agent.chat(req.message, req.history, STATE["profile"], enriched, focus)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
