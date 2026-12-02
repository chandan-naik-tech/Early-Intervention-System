"""Connection settings: everything is read from backend/.env"""
import os
try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = lambda *a, **k: None
BASE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE, ".env"))
DB_PATH = os.path.join(BASE, os.getenv("DB_FILE", "portal.db"))   # legacy SQLite file used for migration
SECRET_KEY = os.getenv("SECRET_KEY", "change-me")

def _resolve_database_url():
    raw = (
        os.getenv("DATABASE_URL")
        or os.getenv("POSTGRES_URL")
        or os.getenv("NEON_DATABASE_URL")
        or ""
    ).strip()
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    return raw

DATABASE_URL = _resolve_database_url()

# Engineering college departments and their branches
DEPARTMENTS = [
    {"code": "CSE", "name": "Computer Science & Engineering", "branches": ["AIML/DS", "CS", "IS"]},
    {"code": "EC", "name": "Electronics & Communication", "branches": []},
    {"code": "ME", "name": "Mechanical Engineering", "branches": []},
    {"code": "CV", "name": "Civil Engineering", "branches": []},
    {"code": "ROBOTICS", "name": "Robotics & Automation", "branches": []},
    {"code": "EE", "name": "Electrical & Electronics", "branches": []},
]
DEPT_CODES = [d["code"] for d in DEPARTMENTS]
DEPT_BRANCHES = {d["code"]: d["branches"] for d in DEPARTMENTS}

def normalize_scope(dept, branch=""):
    d = (dept or "").strip().upper()
    if d not in DEPT_BRANCHES:
        d = "CSE"
    valid_branches = DEPT_BRANCHES[d]
    b = (branch or "").strip()
    if valid_branches:
        match = next((x for x in valid_branches if x.lower() == b.lower()), None)
        b = match or valid_branches[0]
    else:
        b = ""
    return d, b

def scope_label(dept, branch=""):
    return f"{dept} · {branch}" if branch else dept
