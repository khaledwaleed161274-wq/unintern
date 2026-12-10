"""
agents/daily_scout_agent.py - Agent: continuous internship discovery.
Responsibility:
  1) Primary channel: query a web search API (config.SEARCH_API_KEY / SEARCH_API_URL) with config.SCOUT_QUERIES
     and turn the hits into unified Opportunity objects.
  2) Fallback channel: if the key is empty, or the search API fails / returns nothing, read the feeds in
     data/sources.json (JSON API such as Remotive, or RSS/Atom). Optionally merge both (SCOUT_MERGE_SOURCES=1).
  3) Clean text, deduplicate (by URL, then by title + company), stamp last_seen, merge with the previous
     sync and store everything in data/opportunities_cache.json.
  4) Never remove an opportunity because it does not fit the student. The only filter is dropping
     non-internship jobs from mixed sources. Classification is done by opportunity_classifier_agent.
The 24-hour loop itself lives in main.py (FastAPI lifespan); this module only exposes the timing helpers.
"""
import hashlib
import html
import json
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
import requests
import config
from schemas import Opportunity, SyncResult

KEYWORD = re.compile(r"intern|trainee|training|placement|co-?op|apprentice|graduate program|fellowship", re.I)
_lock = threading.Lock()   # prevents two syncs at once (24h loop + Sync Now button)
UA = {"User-Agent": "UniInternHub/1.0"}


# ---------- Helpers ----------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clean(text) -> str:
    t = re.sub(r"<[^>]+>", " ", html.unescape(str(text or "")))
    return re.sub(r"\s+", " ", t).strip()[:700]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _key(title: str, company: str) -> str:
    return hashlib.sha1(f"{_norm(title)}|{_norm(company)}".encode()).hexdigest()[:12]


def _dig(obj, path: str):
    """Read a dotted path such as 'data.items' from parsed JSON."""
    for part in filter(None, path.split(".")):
        obj = obj.get(part) if isinstance(obj, dict) else None
    return obj


def _err(e: Exception) -> str:
    """Short, key-safe error label (never includes URLs, which may carry credentials)."""
    code = getattr(getattr(e, "response", None), "status_code", None)
    return f"{type(e).__name__}{f' {code}' if code else ''}"


# ---------- Channel 1: web search API ----------
def _provider() -> str:
    if config.SEARCH_PROVIDER in ("serper", "brave", "serpapi"):
        return config.SEARCH_PROVIDER
    host = urlparse(config.SEARCH_API_URL).netloc.lower()
    return "brave" if "brave.com" in host else "serpapi" if "serpapi.com" in host else "serper"


def _search_hits(query: str) -> list[dict]:
    """One search request -> [{title, url, snippet}], whatever the provider."""
    n, prov, url, key = config.SEARCH_RESULTS_PER_QUERY, _provider(), config.SEARCH_API_URL, config.SEARCH_API_KEY
    if prov == "brave":
        r = requests.get(url, params={"q": query, "count": min(n, 20)}, timeout=config.SCOUT_TIMEOUT,
                         headers={**UA, "X-Subscription-Token": key, "Accept": "application/json"})
        r.raise_for_status()
        rows = (r.json().get("web") or {}).get("results") or []
        return [{"title": x.get("title"), "url": x.get("url"), "snippet": x.get("description")} for x in rows]
    if prov == "serpapi":
        r = requests.get(url, params={"q": query, "api_key": key, "num": n, "engine": "google"},
                         timeout=config.SCOUT_TIMEOUT, headers=UA)
        r.raise_for_status()
        rows = r.json().get("organic_results") or []
        return [{"title": x.get("title"), "url": x.get("link"), "snippet": x.get("snippet")} for x in rows]
    r = requests.post(url, json={"q": query, "num": n}, timeout=config.SCOUT_TIMEOUT,      # Serper (default)
                      headers={**UA, "X-API-KEY": key, "Content-Type": "application/json"})
    r.raise_for_status()
    rows = r.json().get("organic") or []
    return [{"title": x.get("title"), "url": x.get("link"), "snippet": x.get("snippet")} for x in rows]


def _company_from(title: str, url: str) -> str:
    """Best-effort employer name: 'Intern at Acme - Apply' -> Acme, otherwise the site the hit came from."""
    m = re.search(r"\s(?:at|@)\s+([^|\u2013\u2014:\-]{2,60}?)\s*(?:[|\u2013\u2014:\-]|$)", title + " ")
    if m:
        return m.group(1).strip()
    host = urlparse(url).netloc.lower().removeprefix("www.")
    parts = host.split(".")
    base = parts[-2] if len(parts) >= 2 else host
    return base.replace("-", " ").title() or "Web result"


def _from_search_hit(hit: dict) -> Opportunity | None:
    title, desc, url = _clean(hit.get("title"))[:140], _clean(hit.get("snippet")), (hit.get("url") or "").strip()
    if not title or not url or not KEYWORD.search(f"{title} {desc}"):        # web results are noisy: keep real internships only
        return None
    company = _company_from(title, url)
    loc = "Remote" if re.search(r"\bremote\b", f"{title} {desc}", re.I) else ""
    return Opportunity(id=f"web-{_key(title, company)}", title=title, company=company, description=desc,
                       url=url, location_text=loc, source="web-search")


def collect_search() -> tuple[list[Opportunity], list[str], int]:
    """Run every configured query. Returns (items, errors, successful_queries)."""
    items, errors, ok = [], [], 0
    for q in config.SCOUT_QUERIES:
        try:
            items += [o for o in map(_from_search_hit, _search_hits(q)) if o]
            ok += 1
        except Exception as e:
            errors.append(f"search '{q[:28]}': {_err(e)}")
        time.sleep(0.25)                                         # be polite to the API
    return items, errors, ok


# ---------- Channel 2: feeds in data/sources.json ----------
def _from_json(src: dict) -> list[Opportunity]:
    r = requests.get(src["url"], params=src.get("params"), timeout=config.SCOUT_TIMEOUT, headers=UA)
    r.raise_for_status()
    items = _dig(r.json(), src.get("items_path", "")) or []
    f, out = src["fields"], []
    for it in items:
        title, company = _clean(it.get(f["title"])), _clean(it.get(f["company"]))
        if not title:
            continue
        desc = _clean(it.get(f.get("description", ""), ""))
        for label, field in src.get("extra", {}).items():       # e.g. "Salary: ..." helps the classifier
            if it.get(field):
                desc += f" {label}: {_clean(it[field])}."
        loc = _clean(it.get(f.get("location", ""), ""))
        loc = f"Remote - {loc}" if src.get("remote") else loc
        out.append(Opportunity(id=f"{src['name']}-{_key(title, company)}", title=title, company=company or src["name"],
                               description=desc, url=it.get(f.get("url", ""), ""), location_text=loc, source=src["name"]))
    return out


def _from_rss(src: dict) -> list[Opportunity]:
    r = requests.get(src["url"], timeout=config.SCOUT_TIMEOUT, headers=UA)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    strip = lambda tag: tag.split("}")[-1]                       # ignore XML namespaces (RSS/Atom)
    out = []
    for node in root.iter():
        if strip(node.tag) not in ("item", "entry"):
            continue
        d = {strip(c.tag): c for c in node}
        title = _clean(d["title"].text) if "title" in d else ""
        link = ""
        if "link" in d:
            link = d["link"].attrib.get("href") or (d["link"].text or "")
        body = next((d[k].text for k in ("description", "summary", "content") if k in d), "")
        if title:
            company = src.get("company", src["name"])
            out.append(Opportunity(id=f"{src['name']}-{_key(title, company)}", title=title, company=company,
                                   description=_clean(body), url=link.strip(), location_text=src.get("location", ""),
                                   source=src["name"]))
    return out


READERS = {"json": _from_json, "rss": _from_rss}


def collect_sources() -> tuple[list[Opportunity], list[str], int]:
    """Read every enabled feed. One failing feed never stops the others."""
    sources = json.loads(config.SOURCES_FILE.read_text(encoding="utf-8")) if config.SOURCES_FILE.exists() else []
    items, errors, ok = [], [], 0
    for src in sources:
        if not src.get("enabled", True):
            continue
        try:
            got = READERS[src["type"]](src)
            if config.SCOUT_REQUIRE_KEYWORD:
                got = [o for o in got if KEYWORD.search(f"{o.title} {o.description[:200]}")]
            items += got
            ok += 1
        except Exception as e:
            errors.append(f"{src.get('name', '?')}: {_err(e)}")
    return items, errors, ok


def collect() -> tuple[list[Opportunity], list[str], str, int]:
    """Search API first, feeds as graceful fallback. Returns (items, errors, via, successful_channels)."""
    if not config.SEARCH_API_KEY:
        items, errors, ok = collect_sources()
        return items, errors, "sources", ok
    items, errors, ok = collect_search()
    if items and not config.SCOUT_MERGE_SOURCES:
        return items, errors, "search_api", ok
    more, more_errors, more_ok = collect_sources()
    if items:                                                    # search worked and merging is on
        return items + more, errors + more_errors, "search_api", ok + more_ok
    return more, errors + more_errors, "sources_fallback", more_ok   # search empty or failed: feeds take over


def dedupe(items: list[Opportunity]) -> list[Opportunity]:
    seen_url, seen_key, out = set(), set(), []
    for o in items:
        k = _key(o.title, o.company)
        if (o.url and o.url in seen_url) or k in seen_key:
            continue
        seen_url.add(o.url); seen_key.add(k); out.append(o)
    return out


# ---------- Storage (cache) ----------
def load_cache() -> dict:
    if config.CACHE_FILE.exists():
        try:
            return json.loads(config.CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"last_sync": None, "items": []}


def load_opportunities() -> list[Opportunity]:
    """Current opportunities: last sync, or the bundled sample data before the first successful sync."""
    cache = load_cache()
    raw = cache["items"] or json.loads(config.INTERNSHIPS_FILE.read_text(encoding="utf-8"))
    return [Opportunity(**x) for x in raw]


def last_sync() -> str | None:
    return load_cache().get("last_sync")


def seconds_until_due() -> float:
    """0 when a sync is due now (never synced, or the interval has elapsed)."""
    ls = last_sync()
    if not ls:
        return 0.0
    elapsed = (_now() - datetime.fromisoformat(ls)).total_seconds()
    return max(0.0, config.SCOUT_INTERVAL_SECONDS - elapsed)


def is_due() -> bool:
    return seconds_until_due() <= 0


# ---------- Sync ----------
def run_sync() -> SyncResult:
    with _lock:
        fresh, errors, via, ok = collect()
        cache, stamp = load_cache(), _now().isoformat()
        existing = [Opportunity(**x) for x in cache["items"]]
        if ok == 0 and errors:                                   # every channel failed: keep the old data and old timestamp
            return SyncResult(added=0, total=len(existing) or len(load_opportunities()),
                              last_sync=cache.get("last_sync") or "", errors=errors, via="failed")
        if fresh:                                                # first successful sync replaces the sample data
            existing = [o for o in existing if o.source != "seed"]
        for o in fresh:
            o.last_seen = stamp
        cutoff = _now() - timedelta(days=config.SCOUT_RETENTION_DAYS)
        keep = [o for o in existing if not o.last_seen or datetime.fromisoformat(o.last_seen) >= cutoff]
        merged = dedupe(fresh + keep)[:config.SCOUT_MAX_ITEMS]   # newest first, then older items that did not reappear
        added = len({o.id for o in merged} - {o.id for o in existing})
        config.CACHE_FILE.write_text(json.dumps({"last_sync": stamp, "items": [o.model_dump() for o in merged]},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
        return SyncResult(added=added, total=len(merged) or len(load_opportunities()), last_sync=stamp,
                          errors=errors, via=via)
