import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
CHROMA_PATH = str(BASE_DIR / "chroma_db")
DB_PATH = str(BASE_DIR / "offerclaw.db")
CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]
