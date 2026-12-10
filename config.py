"""
config.py - central settings for the project.
Responsibility: one place to change any setting (model, paths, timeouts, search API, scout schedule).
No business logic lives here; every other file imports from it.
Every value can be overridden with an environment variable or a .env file, without touching the code.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_env():
    """Tiny .env reader (no extra libraries). Existing environment variables always win."""
    f = BASE_DIR / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.strip()
                if v[:1] in ("'", '"'):                      # quoted value: keep everything inside the quotes
                    v = v.strip(v[0])
                else:                                        # unquoted value: drop a trailing "  # comment"
                    v = v.split(" #", 1)[0].strip()
                os.environ.setdefault(k.strip(), v)


_load_env()


def _int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except ValueError:
        return default


# ---------- Paths ----------
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"      # generated PDFs + student profile + tracking
OUTPUT_DIR.mkdir(exist_ok=True)
INTERNSHIPS_FILE = DATA_DIR / "internships.json"        # sample data shown until the first successful sync
SOURCES_FILE = DATA_DIR / "sources.json"                # fallback feeds (Remotive, RSS...) - editable
CACHE_FILE = DATA_DIR / "opportunities_cache.json"      # result of the last sync
TRACKING_FILE = OUTPUT_DIR / "tracking.json"            # Saved / Prepared / Applied

# ---------- AI model provider ----------
# ollama            : free local model (default)
# openai_compatible : any cloud service exposing the OpenAI chat API
# none              : disable AI completely (rule-based fallbacks only)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")

# ---------- Local Ollama ----------
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

# ---------- Cloud model ----------
CLOUD_BASE_URL = os.getenv("CLOUD_BASE_URL", "https://api.openai.com/v1")
CLOUD_API_KEY = os.getenv("CLOUD_API_KEY", "")
CLOUD_MODEL = os.getenv("CLOUD_MODEL", "gpt-4o-mini")

# ---------- Connection behaviour ----------
LLM_TIMEOUT = _int("LLM_TIMEOUT", 25)         # seconds before giving up on the model
LLM_COOLDOWN = _int("LLM_COOLDOWN", 30)       # after a failure, skip the model for this many seconds

# ---------- Use the model for classification / proximity? (1 = yes) ----------
LLM_CLASSIFY = os.getenv("LLM_CLASSIFY", "0") == "1"
LLM_PROXIMITY = os.getenv("LLM_PROXIMITY", "0") == "1"

# ---------- Optional font for non-Latin text inside the CV PDF ----------
PDF_FONT_PATH = os.getenv("PDF_FONT_PATH", "")

# ---------- Web search API (primary discovery channel) ----------
# SEARCH_API_KEY empty -> the scout falls back to data/sources.json automatically.
# SEARCH_API_URL decides the provider (auto-detected from the host):
#   https://google.serper.dev/search      (default, Serper)
#   https://api.search.brave.com/res/v1/web/search   (Brave Search)
#   https://serpapi.com/search.json       (SerpAPI)
# Set SEARCH_PROVIDER to serper | brave | serpapi only if auto-detection is not enough.
SEARCH_API_KEY = os.getenv("SEARCH_API_KEY", "")
SEARCH_API_URL = os.getenv("SEARCH_API_URL", "https://google.serper.dev/search")
SEARCH_PROVIDER = os.getenv("SEARCH_PROVIDER", "").lower()
SEARCH_RESULTS_PER_QUERY = _int("SEARCH_RESULTS_PER_QUERY", 10, 1)

# ---------- Internship search queries (separate them with | in the environment) ----------
DEFAULT_SCOUT_QUERIES = [
    "software engineering internship for university students",
    "data analyst internship",
    "machine learning internship",
    "UI UX design internship",
    "digital marketing internship",
    "mechanical engineering internship",
    "finance accounting internship",
    "cyber security internship",
    "paid internship for students",
    "remote internship for students",
]
SCOUT_QUERIES = [q.strip() for q in os.getenv("SCOUT_QUERIES", "|".join(DEFAULT_SCOUT_QUERIES)).split("|") if q.strip()]

# ---------- Continuous scout (runs inside the FastAPI process) ----------
SCOUT_ENABLED = os.getenv("SCOUT_ENABLED", "1") == "1"
SCOUT_INTERVAL_SECONDS = _int("SCOUT_INTERVAL_SECONDS", 86400, 60)   # 86400 = every 24 hours
SCOUT_RETRY_SECONDS = _int("SCOUT_RETRY_SECONDS", 300, 30)           # first retry delay after a failed run
SCOUT_RETRY_MAX_SECONDS = _int("SCOUT_RETRY_MAX_SECONDS", 3600, 60)  # retries back off up to this delay
SCOUT_TIMEOUT = _int("SCOUT_TIMEOUT", 15)
SCOUT_MAX_ITEMS = _int("SCOUT_MAX_ITEMS", 300, 1)
SCOUT_RETENTION_DAYS = _int("SCOUT_RETENTION_DAYS", 45)               # listings missing from every source expire after this
SCOUT_REQUIRE_KEYWORD = os.getenv("SCOUT_REQUIRE_KEYWORD", "1") == "1"  # drop non-internship jobs from mixed sources
SCOUT_MERGE_SOURCES = os.getenv("SCOUT_MERGE_SOURCES", "0") == "1"    # 1 = also read data/sources.json when the search API works
