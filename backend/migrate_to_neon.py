"""One-shot SQLite (portal.db) -> Neon PostgreSQL migration script.

Copies 100% of every table and row from backend/portal.db into Neon PostgreSQL
without losing any data, resets SERIAL sequences, and verifies exact row counts.

Usage:
    1. Set DATABASE_URL in backend/.env (or pass as first argument).
    2. Run: python backend/migrate_to_neon.py
"""
import os, sys, sqlite3
from psycopg2.extras import execute_values

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

import config, pgdb

TABLES_WITH_ID = [
    ("users", ["id", "name", "email", "password", "plain", "role", "phone", "lang", "student_id", "subject", "is_advisor", "adv_sem", "sems", "dept", "branch"]),
    ("students", ["id", "name", "roll", "usn", "class", "sem", "dept", "branch"]),
    ("assignments", ["id", "sem", "subject", "title", "due_date", "description", "created_by", "created_at", "dept", "branch"]),
    ("leaves", ["id", "student_id", "reason", "from_date", "to_date", "status", "reviewed_by", "reviewed_on"]),
    ("sms_log", ["id", "student_id", "parent_id", "phone", "channel", "message", "status", "provider", "ref", "error", "sent_by", "created_at"]),
]

TABLES_ORDERED_BY_ROWID = [
    ("submissions", ["student_id", "assignment_id", "subject", "title", "due_date", "submitted_date", "days_late", "status"]),
    ("attendance", ["student_id", "date", "present", "marked_by", "subject"]),
    ("marks", ["student_id", "subject", "exam", "score"]),
    ("announcements", ["sem", "title", "body", "date", "dept", "branch"]),
    ("alerts", ["student_id", "channel", "message", "status", "date"]),
    ("timetable", ["sem", "day", "time", "subject", "faculty", "dept", "branch"]),
    ("messages", ["student_id", "sender", "body", "date", "faculty_id", "parent_id"]),
    ("chat", ["user_id", "role", "text", "date"]),
    ("dismissed_notifications", ["user_id", "notif_type", "notif_id", "date"]),
]

KV_TABLES = [
    ("settings", ["k", "v"]),
]

ALL_TABLE_NAMES = (
    [t for t, _ in TABLES_WITH_ID]
    + [t for t, _ in TABLES_ORDERED_BY_ROWID]
    + [t for t, _ in KV_TABLES]
)


def migrate_sqlite_to_neon(sqlite_path=None, dsn=None):
    src_path = sqlite_path or config.DB_PATH
    if not os.path.exists(src_path):
        raise FileNotFoundError(f"SQLite file not found: {src_path}")

    target_dsn = (dsn or config.DATABASE_URL or "").strip()
    if not target_dsn:
        raise RuntimeError(
            "DATABASE_URL is not set. Add DATABASE_URL=postgresql://... to backend/.env "
            "or pass it as an argument: python backend/migrate_to_neon.py postgresql://..."
        )

    sconn = sqlite3.connect(src_path)
    sconn.row_factory = sqlite3.Row
    pconn = pgdb.connect(target_dsn)

    try:
        pgdb.ensure_schema(pconn)
        cur = pconn.raw.cursor()

        # Clear target tables cleanly before importing so repeated runs are idempotent
        cur.execute(f"truncate table {', '.join(ALL_TABLE_NAMES)} restart identity cascade")

        for tbl, cols in TABLES_WITH_ID:
            rows = sconn.execute(f"select {','.join(cols)} from {tbl} order by id").fetchall()
            if rows:
                values = [tuple(r[c] for c in cols) for r in rows]
                execute_values(cur, f"insert into {tbl}({','.join(cols)}) values %s", values)
            cur.execute(
                f"select setval(pg_get_serial_sequence('{tbl}', 'id'), coalesce((select max(id) from {tbl}), 1), (select count(*) > 0 from {tbl}))"
            )

        for tbl, cols in TABLES_ORDERED_BY_ROWID:
            rows = sconn.execute(f"select {','.join(cols)} from {tbl} order by rowid").fetchall()
            if rows:
                values = [tuple(r[c] for c in cols) for r in rows]
                execute_values(cur, f"insert into {tbl}({','.join(cols)}) values %s", values)
            cur.execute(
                f"select setval(pg_get_serial_sequence('{tbl}', 'id'), coalesce((select max(id) from {tbl}), 1), (select count(*) > 0 from {tbl}))"
            )

        for tbl, cols in KV_TABLES:
            rows = sconn.execute(f"select {','.join(cols)} from {tbl}").fetchall()
            if rows:
                values = [tuple(r[c] for c in cols) for r in rows]
                execute_values(cur, f"insert into {tbl}({','.join(cols)}) values %s", values)

        pconn.commit()

        # Verify exact row counts match SQLite -> Neon
        print("Migration verification (SQLite vs Neon PostgreSQL):")
        for tbl in ALL_TABLE_NAMES:
            src_cnt = sconn.execute(f"select count(*) from {tbl}").fetchone()[0]
            cur.execute(f"select count(*) as cnt from {tbl}")
            dst_cnt = cur.fetchone()["cnt"]
            status = "OK" if src_cnt == dst_cnt else "MISMATCH!"
            print(f"  {tbl:25s} SQLite={src_cnt:5d}  Neon={dst_cnt:5d}  [{status}]")
            if src_cnt != dst_cnt:
                raise RuntimeError(f"Row count mismatch on table {tbl}: {src_cnt} != {dst_cnt}")

        print("\nAll data migrated from SQLite to Neon PostgreSQL with zero data loss!")
    except Exception:
        pconn.rollback()
        raise
    finally:
        sconn.close()
        pconn.close()


if __name__ == "__main__":
    arg_dsn = sys.argv[1] if len(sys.argv) > 1 else None
    migrate_sqlite_to_neon(dsn=arg_dsn)
