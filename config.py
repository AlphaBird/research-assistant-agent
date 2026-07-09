import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

STATIC_DIR = BASE_DIR / "static"
DATA_DIR = BASE_DIR / "data"

CURSOR_API_KEY = os.getenv("CURSOR_API_KEY", "")
CURSOR_MODEL = os.getenv("CURSOR_MODEL", "composer-2.5")

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")

MAX_FETCH_URLS = int(os.getenv("MAX_FETCH_URLS", "5"))
MAX_SEARCH_QUERIES = int(os.getenv("MAX_SEARCH_QUERIES", "2"))
MAX_CONFERENCE_PAPERS = int(os.getenv("MAX_CONFERENCE_PAPERS", "30"))
DBLP_MAX_HITS = int(os.getenv("DBLP_MAX_HITS", "100"))
CONFERENCE_ENRICH_ABSTRACTS = os.getenv("CONFERENCE_ENRICH_ABSTRACTS", "true").lower() == "true"
ROUTER_USE_LLM = os.getenv("ROUTER_USE_LLM", "true").lower() == "true"
ANSWER_FIRST = os.getenv("ANSWER_FIRST", "true").lower() == "true"

FETCH_TIMEOUT_SEC = 15
MAX_FETCH_BYTES = 512_000
