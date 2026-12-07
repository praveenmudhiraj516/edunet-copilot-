import os
from pathlib import Path
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
STORAGE_DIR = BASE_DIR / "storage"
COURSE_FILES_DIR = STORAGE_DIR / "course_files"
RECEIPTS_DIR = STORAGE_DIR / "receipts"
VECTOR_DB_DIR = STORAGE_DIR / "vector_db"

for _dir in (COURSE_FILES_DIR, RECEIPTS_DIR, VECTOR_DB_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

DB_PATH = os.getenv("EDUPILOT_DB_PATH", str(BASE_DIR / "edupilot.db"))
SCHEMA_PATH = str(DATABASE_DIR / "schema.sql")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

CHUNK_SIZE_WORDS = 350
CHUNK_OVERLAP_WORDS = 50
CURRENCY_SYMBOL = "Rs."
