import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR.parent / ".env")

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen/qwen-turbo")
EMBED_MODEL = os.getenv("EMBED_MODEL", "openai/text-embedding-3-small")
MAX_CRAWL_URLS = int(os.getenv("MAX_CRAWL_URLS", "30"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "500"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "50"))
CHROMA_PATH = str(BASE_DIR / "chroma_db")
DB_PATH = str(BASE_DIR / "offerclaw.db")
CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
]
