"""Neon PostgreSQL database adapter and schema manager."""
import psycopg2
from psycopg2 import IntegrityError, OperationalError, InterfaceError
from psycopg2.extras import RealDictCursor
import config

SCHEMA_SQL = """
create table if not exists users(
    id serial primary key,
    name text,
    email text unique,
    password text,
    plain text,
    role text,
    phone text,
    lang text,
    student_id integer,
    subject text,
    is_advisor integer default 0,
    adv_sem integer,
    sems text default '',
    dept text default 'CSE',
    branch text default ''
);
create table if not exists students(
    id serial primary key,
    name text,
    roll text,
    usn text,
    class text,
    sem integer,
    dept text default 'CSE',
    branch text default ''
);
create table if not exists attendance(
    id serial primary key,
    student_id integer,
    date text,
    present integer,
    marked_by text,
    subject text default ''
);
create unique index if not exists ux_att on attendance(student_id, date, subject);
create table if not exists marks(
    id serial primary key,
    student_id integer,
    subject text,
    exam text,
    score integer
);
create table if not exists submissions(
    id serial primary key,
    student_id integer,
    assignment_id integer default 0,
    subject text default '',
    title text,
    due_date text default '',
    submitted_date text default '',
    days_late integer default 0,
    status text default 'submitted'
);
create table if not exists assignments(
    id serial primary key,
    sem integer,
    subject text,
    title text,
    due_date text,
    description text default '',
    created_by text default 'Faculty',
    created_at timestamp default current_timestamp,
    dept text default 'CSE',
    branch text default ''
);
create table if not exists announcements(
    id serial primary key,
    sem integer,
    title text,
    body text,
    date text default (current_date::text),
    dept text default 'CSE',
    branch text default ''
);
create table if not exists alerts(
    id serial primary key,
    student_id integer,
    channel text,
    message text,
    status text,
    date timestamp default current_timestamp
);
create table if not exists timetable(
    id serial primary key,
    sem integer,
    day text,
    time text,
    subject text,
    faculty text,
    dept text default 'CSE',
    branch text default ''
);
create table if not exists messages(
    id serial primary key,
    student_id integer,
    sender text,
    body text,
    date timestamp default current_timestamp,
    faculty_id integer,
    parent_id integer
);
create table if not exists chat(
    id serial primary key,
    user_id integer,
    role text,
    text text,
    date timestamp default current_timestamp
);
create table if not exists settings(
    k text primary key,
    v text
);
create table if not exists leaves(
    id serial primary key,
    student_id integer,
    reason text,
    from_date text,
    to_date text,
    status text default 'Pending',
    reviewed_by text,
    reviewed_on text
);
create table if not exists dismissed_notifications(
    id serial primary key,
    user_id integer,
    notif_type text,
    notif_id integer,
    date timestamp default current_timestamp
);
create table if not exists sms_log(
    id serial primary key,
    student_id integer,
    parent_id integer,
    phone text,
    channel text,
    message text,
    status text,
    provider text,
    ref text,
    error text,
    sent_by text,
    created_at timestamp default current_timestamp
);

create index if not exists idx_asg_sem_sub on assignments(sem, subject);
create index if not exists idx_subs_asg_sid on submissions(assignment_id, student_id);
create index if not exists idx_att_sid_date on attendance(student_id, date);
create index if not exists idx_att_date_sub on attendance(date, subject);
create index if not exists idx_marks_sid_sub on marks(student_id, subject);
create index if not exists idx_tt_sem_day on timetable(sem, day);
create index if not exists idx_tt_scope on timetable(dept, branch, sem, day);
create index if not exists idx_subs_sid on submissions(student_id);
create index if not exists idx_alerts_sid on alerts(student_id);
create index if not exists idx_leaves_sid on leaves(student_id);
create index if not exists idx_students_sem on students(sem);
create index if not exists idx_students_scope on students(dept, branch, sem);
create index if not exists idx_users_scope on users(role, dept, branch);
create index if not exists idx_asg_scope on assignments(dept, branch, sem);
create index if not exists idx_ann_scope on announcements(dept, branch, sem);
create index if not exists idx_notif_dismiss on dismissed_notifications(user_id, notif_type, notif_id);
"""


from psycopg2 import pool as _pg_pool
import threading

_pools = {}
_pool_lock = threading.Lock()


def _normalize_url(dsn=None):
    url = (dsn or config.DATABASE_URL or "").strip()
    if not url:
        raise OperationalError(
            "DATABASE_URL is not configured. Add your Neon PostgreSQL connection string "
            "as DATABASE_URL in backend/.env (or Vercel Environment Variables)."
        )
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


def _get_pool(url):
    p = _pools.get(url)
    if p is None:
        with _pool_lock:
            p = _pools.get(url)
            if p is None:
                p = _pg_pool.ThreadedConnectionPool(
                    1, 10, dsn=url, cursor_factory=RealDictCursor, connect_timeout=10
                )
                _pools[url] = p
    return p


def _open_raw(dsn=None):
    url = _normalize_url(dsn)
    return _get_pool(url).getconn()


class PGConnection:
    """Pooled psycopg2 wrapper supporting .execute(sql, params) and transparent reconnects."""

    def __init__(self, dsn=None):
        self.url = _normalize_url(dsn)
        self._pool = _get_pool(self.url)
        self._conn = self._pool.getconn()

    def _recycle_conn(self):
        if self._conn is not None:
            try:
                self._pool.putconn(self._conn, close=True)
            except Exception:
                pass
            self._conn = None
        self._conn = self._pool.getconn()

    def _ensure_open(self):
        if self._conn is None or self._conn.closed:
            self._recycle_conn()

    def execute(self, sql, params=()):
        self._ensure_open()
        cur = self._conn.cursor()
        try:
            cur.execute(sql, params or None)
            return cur
        except (OperationalError, InterfaceError):
            self._recycle_conn()
            cur = self._conn.cursor()
            cur.execute(sql, params or None)
            return cur

    def executemany(self, sql, seq):
        self._ensure_open()
        cur = self._conn.cursor()
        try:
            cur.executemany(sql, seq)
            return cur
        except (OperationalError, InterfaceError):
            self._recycle_conn()
            cur = self._conn.cursor()
            cur.executemany(sql, seq)
            return cur

    def commit(self):
        if self._conn and not self._conn.closed:
            self._conn.commit()

    def rollback(self):
        if self._conn and not self._conn.closed:
            self._conn.rollback()

    def close(self):
        if self._conn is not None:
            conn = self._conn
            self._conn = None
            try:
                if not conn.closed:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                    self._pool.putconn(conn)
                else:
                    self._pool.putconn(conn, close=True)
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass

    @property
    def raw(self):
        self._ensure_open()
        return self._conn


def connect(dsn=None):
    return PGConnection(dsn)


def ensure_schema(conn=None):
    own = conn is None
    c = connect() if own else conn
    try:
        cur = c.raw.cursor()
        cur.execute(SCHEMA_SQL)
        c.commit()
    finally:
        if own:
            c.close()
