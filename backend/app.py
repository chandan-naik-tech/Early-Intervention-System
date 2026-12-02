import os, threading, traceback
from functools import wraps
from flask import Flask, g, render_template, request, redirect, session, flash
from werkzeug.security import check_password_hash, generate_password_hash
import config, pgdb, ml, ai_summary, alerts
from i18n import tr, get_bundle, SUPPORTED_LANGUAGES

# Pre-warm ML models in background so first request is instant
threading.Thread(target=ml._get, daemon=True).start()
app = Flask(__name__, template_folder="../frontend/templates", static_folder="../frontend/static")
app.secret_key = config.SECRET_KEY
THRESH = 75
TITLE = "AI-Driven Early Intervention System for Educational Institutions"
_schema_checked = False

def db():
    if "db" not in g:
        g.db = pgdb.connect()
    return g.db
@app.teardown_appcontext
def close(_):
    d = g.pop("db", None)
    if d: d.close()
def q(sql, a=(), one=False):
    r = db().execute(sql, a).fetchall()
    return (r[0] if r else None) if one else r
def run(sql, a=()):
    db().execute(sql, a); db().commit()

@app.template_filter("t12")
def t12(t):
    try: h, m = str(t).split(":")[:2]; h = int(h); return f"{(h % 12) or 12}:{m} {'AM' if h < 12 else 'PM'}"
    except Exception: return t

@app.errorhandler(pgdb.OperationalError)
def busy(e):
    msg = "Unable to connect to Neon PostgreSQL database. Check DATABASE_URL in backend/.env or Vercel environment variables."
    if request.method == "POST": flash(msg); return redirect(request.referrer or "/")
    return msg, 503

@app.errorhandler(500)
def server_error(e):
    traceback.print_exc()
    return "Internal Server Error", 500

def migrate():
    """Ensures the Neon PostgreSQL schema, columns, indexes, and default Admin exist."""
    global _schema_checked
    if not config.DATABASE_URL:
        return
    c = pgdb.connect()
    try:
        # Fast-path: 1 round-trip check when schema and seed data are already initialized
        try:
            chk = c.execute("""
                select
                    to_regclass('public.sms_log') is not null as has_tables,
                    exists(select 1 from information_schema.columns where table_schema='public' and table_name='users' and column_name='branch') as has_branch,
                    exists(select 1 from users where role='admin') as has_admin,
                    exists(select 1 from settings where k='breaks') as has_settings,
                    exists(select 1 from students s where s.id not in (select student_id from users where role='student' and student_id is not null)) as missing_stu
            """).fetchone()
            if chk and chk["has_tables"] and chk["has_branch"] and chk["has_admin"] and chk["has_settings"] and not chk["missing_stu"]:
                _schema_checked = True
                return
        except Exception:
            c.rollback()

        pgdb.ensure_schema(c)
        def cols(t):
            return [r["column_name"] for r in c.execute(
                "select column_name from information_schema.columns where table_schema='public' and table_name=%s",
                (t,)
            ).fetchall()]

        for tbl in ("users", "students", "timetable", "assignments", "announcements"):
            tcols = cols(tbl)
            if "dept" not in tcols:
                c.execute(f"alter table {tbl} add column dept text default 'CSE'")
            if "branch" not in tcols:
                c.execute(f"alter table {tbl} add column branch text default ''")

        # Ensure every existing student has a student login account in users
        stu_rows = c.execute("""
            select s.id, s.name, s.usn, s.dept, s.branch,
                   (select phone from users u where u.student_id=s.id and u.role='parent' order by u.id limit 1) as pphone,
                   (select lang from users u where u.student_id=s.id and u.role='parent' order by u.id limit 1) as plang
            from students s
            where s.id not in (select student_id from users where role='student' and student_id is not null)
        """).fetchall()
        for row in stu_rows:
            s_id = row["id"]
            base_code = (row["usn"] or f"stu{s_id}").strip().lower()
            stu_email = f"{base_code}@student.edu"
            if c.execute("select 1 from users where lower(email)=%s", (stu_email,)).fetchone():
                stu_email = f"{base_code}_{s_id}@student.edu"
            stu_pw = base_code
            c.execute(
                "insert into users(name,email,password,plain,role,phone,lang,student_id,dept,branch) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (row["name"], stu_email, generate_password_hash(stu_pw), stu_pw, "student", row["pphone"], row["plang"] or "English", s_id, row["dept"] or "CSE", row["branch"] if row["branch"] is not None else "AIML/DS")
            )

        # Ensure at least the default Admin exists on a brand new empty Neon DB
        if not c.execute("select 1 from users where role='admin' limit 1").fetchone():
            c.execute(
                "insert into users(name,email,password,plain,role,dept,branch) values(%s,%s,%s,%s,%s,%s,%s)",
                ("Admin", "admin@demo.com", generate_password_hash("admin123"), "admin123", "admin", "ALL", "")
            )

        if not c.execute("select 1 from settings where k='breaks'").fetchone():
            c.execute("insert into settings(k, v) values('breaks', '1') on conflict (k) do nothing")
        c.commit()
        _schema_checked = True
    finally:
        c.close()

def _build_analysis(att_val, raw_avg, max_s, late_val):
    att = float(att_val or 0)
    raw = float(raw_avg or 0)
    mx = float(max_s or 0)
    avg_for_ml = (raw * 4.0) if (mx <= 25 and raw > 0) else raw
    late = float(late_val or 0)
    a = dict(att=round(att, 1), avg=round(raw, 1), late=round(late, 1))
    a["pred"] = float(ml.predict(a["att"], avg_for_ml, a["late"]))
    why = []
    if a["att"] < THRESH: why.append(f"Attendance below {THRESH}%")
    if a["pred"] < 40: why.append("Predicted final score below 40")
    a["risk"], a["why"] = bool(why), why
    return a

def analyse(s):
    sid = s["id"] if isinstance(s, dict) else int(s)
    r = q("""
        select
            (select avg(present)*100 from attendance where student_id=%s) as att,
            (select avg(score) from marks where student_id=%s) as avg_s,
            (select max(score) from marks where student_id=%s) as max_s,
            (select avg(days_late) from submissions where student_id=%s) as late
    """, (sid, sid, sid, sid), True)
    return _build_analysis(r["att"], r["avg_s"], r["max_s"], r["late"]) if r else _build_analysis(0, 0, 0, 0)

def analyse_batch(students):
    """Compute analyse() dict for many students in a single PostgreSQL round-trip."""
    sids = [int(s["id"] if isinstance(s, dict) else s) for s in students]
    if not sids:
        return {}
    rows = q("""
        with sids as (select unnest(%s::int[]) as sid),
        att as (select student_id, avg(present)*100 as att from attendance where student_id = any(%s) group by student_id),
        mk  as (select student_id, avg(score) as avg_s, max(score) as max_s from marks where student_id = any(%s) group by student_id),
        sub as (select student_id, avg(days_late) as late from submissions where student_id = any(%s) group by student_id)
        select sids.sid, att.att, mk.avg_s, mk.max_s, sub.late
        from sids
        left join att on att.student_id = sids.sid
        left join mk  on mk.student_id  = sids.sid
        left join sub on sub.student_id = sids.sid
    """, (sids, sids, sids, sids))
    return {r["sid"]: _build_analysis(r["att"], r["avg_s"], r["max_s"], r["late"]) for r in rows}

analyse.batch = analyse_batch

def need(*roles):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            return f(*a, **k) if session.get("role") in roles else redirect("/")
        return w
    return deco

def cur_scope():
    role = session.get("role")
    if role in ("parent", "student"):
        row = q("select s.dept, s.branch from users u join students s on s.id=u.student_id where u.id=%s", (session.get("uid"),), True)
        if row:
            return config.normalize_scope(row["dept"], row["branch"])
    elif role == "faculty":
        row = q("select dept, branch from users where id=%s", (session.get("uid"),), True)
        if row:
            return config.normalize_scope(row["dept"], row["branch"])
    return config.normalize_scope(session.get("dept", "CSE"), session.get("branch", "AIML/DS"))

def cur_dept():
    return cur_scope()[0]

def cur_branch():
    return cur_scope()[1]

def allowed_sems():
    if session.get("role") == "admin": return list(range(1, 9))
    u = q("select sems from users where id=%s", (session["uid"],), True)
    return sorted({int(x) for x in (u["sems"] or "").split(",") if x.strip().isdigit()})
def cur_sem():
    if session.get("role") in ("parent", "student"):
        row = q("select s.sem v from users u join students s on s.id=u.student_id where u.id=%s", (session["uid"],), True)
        return row["v"] if row else 1
    al = allowed_sems(); s = request.args.get("sem", type=int) or session.get("sem")
    if s not in al: s = al[0] if al else 1
    session["sem"] = s; return s
def can_adv(sem):
    if session.get("role") == "admin": return True
    u = q("select adv_sem v from users where id=%s", (session["uid"],), True) if session.get("role") == "faculty" else None
    return bool(u and u["v"] == sem)
def adv_ok(): return can_adv(cur_sem())
def advisor(f):
    @wraps(f)
    def w(*a, **k):
        if adv_ok(): return f(*a, **k)
        flash("Only this semester's class advisor or admin can do that."); return redirect("/staff")
    return w
@app.context_processor
def inject():
    cur_l = session.get("lang") or "English"
    def T(s): return tr(s, cur_l)
    base_dict = dict(
        TITLE=TITLE, cur_lang=cur_l, T=T, tr_bundle=get_bundle(cur_l), languages=SUPPORTED_LANGUAGES,
        DEPARTMENTS=config.DEPARTMENTS, DEPT_BRANCHES=config.DEPT_BRANCHES, scope_label=config.scope_label
    )
    if not session.get("uid"): return base_dict
    d, b = cur_scope()
    role = session.get("role")
    base_dict.update(
        adv=adv_ok(),
        admin=(role == "admin"),
        is_student=(role == "student"),
        is_viewer=(role in ("parent", "student")),
        dept=d,
        branch=b,
        scope_text=config.scope_label(d, b),
        sem=cur_sem(),
        sems=[] if role in ("parent", "student") else allowed_sems()
    )
    return base_dict

@app.route("/set-lang/<new_lang>")
def set_lang(new_lang):
    new_lang = new_lang.strip().capitalize()
    if new_lang in SUPPORTED_LANGUAGES:
        session["lang"] = new_lang
        if session.get("uid"):
            try:
                run("update users set lang=%s where id=%s", (new_lang, session["uid"]))
            except Exception:
                pass
    ref = request.referrer
    if not ref or "/set-lang" in ref:
        r = session.get("role")
        ref = "/student" if r == "student" else "/parent" if r == "parent" else "/staff"
    return redirect(ref)

@app.before_request
def _ensure_ready_and_admin_scope():
    global _schema_checked
    if not _schema_checked and request.endpoint != "static":
        migrate()
    if session.get("uid") and session.get("role") == "admin" and not session.get("scope_chosen"):
        if request.endpoint not in ("admin_choose_dept", "set_scope", "logout", "set_lang", "static"):
            return redirect("/admin/choose-department")

@app.route("/admin/choose-department")
@need("admin")
def admin_choose_dept():
    return render_template("admin_dept.html")

@app.route("/set-scope", methods=["GET", "POST"])
@need("admin")
def set_scope():
    d = request.values.get("dept", "CSE")
    b = request.values.get("branch", "")
    nd, nb = config.normalize_scope(d, b)
    session["dept"] = nd
    session["branch"] = nb
    session["scope_chosen"] = True
    session["sem"] = 1
    ref = request.referrer or "/staff"
    # Drop stale semester/subject/assignment query params when switching department/branch
    from urllib.parse import urlparse
    path = urlparse(ref).path if ref else "/staff"
    if not path or path in ("/", "/set-scope", "/admin/choose-department"):
        path = "/staff"
    return redirect(path)

def _aimlds_demo_creds():
    creds = {}
    p = q("select email, plain from users where role='parent' and dept='CSE' and branch='AIML/DS' order by id limit 1", one=True)
    if p: creds["parent"] = [p["email"], p["plain"] or ""]
    st = q("select u.email, u.plain, s.usn from users u left join students s on s.id=u.student_id where u.role='student' and u.dept='CSE' and u.branch='AIML/DS' order by u.id limit 1", one=True)
    if st: creds["student"] = [st["usn"] or st["email"], st["plain"] or ""]
    adv = q("select email, plain from users where role='faculty' and is_advisor=1 and dept='CSE' and branch='AIML/DS' order by id limit 1", one=True)
    if adv: creds["advisor"] = [adv["email"], adv["plain"] or ""]
    fac = q("select email, plain from users where role='faculty' and is_advisor=0 and dept='CSE' and branch='AIML/DS' order by id limit 1", one=True)
    if not fac: fac = adv
    if fac: creds["faculty"] = [fac["email"], fac["plain"] or ""]
    adm = q("select email, plain from users where role='admin' order by id limit 1", one=True)
    if adm: creds["admin"] = [adm["email"], adm["plain"] or ""]
    return creds

@app.route("/", methods=["GET", "POST"])
def login():
    if session.get("uid") and request.method == "GET":
        r = session.get("role")
        if r == "admin" and not session.get("scope_chosen"):
            return redirect("/admin/choose-department")
        return redirect("/student" if r == "student" else "/parent" if r == "parent" else "/staff")
    want = request.values.get("role", "").strip()
    sel_dept_raw = request.values.get("dept", "").strip()
    sel_branch_raw = request.values.get("branch", "").strip()
    sel_dept, sel_branch = config.normalize_scope(sel_dept_raw, sel_branch_raw) if sel_dept_raw else ("", "")
    demo_creds = _aimlds_demo_creds()
    if request.method == "POST":
        dept, branch = config.normalize_scope(sel_dept_raw, sel_branch_raw)
        ident = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "")
        if want == "student":
            u = q(
                "select u.* from users u left join students s on s.id=u.student_id "
                "where u.role='student' and (lower(u.email)=%s or lower(s.usn)=%s) limit 1",
                (ident, ident), True
            )
        else:
            u = q("select * from users where lower(email)=%s", (ident,), True)
        kind = None if not u else (
            "admin" if u["role"] == "admin" else
            "parent" if u["role"] == "parent" else
            "student" if u["role"] == "student" else
            "advisor" if u["is_advisor"] else
            "faculty"
        )
        cur_l = session.get("lang") or "English"
        if u and check_password_hash(u["password"], pw) and kind == want:
            if u["role"] != "admin":
                u_dept, u_branch = config.normalize_scope(
                    u["dept"] if "dept" in u.keys() else "CSE",
                    u["branch"] if "branch" in u.keys() else ""
                )
                if (u_dept, u_branch) != (dept, branch):
                    flash(f"This account belongs to {config.scope_label(u_dept, u_branch)}, not {config.scope_label(dept, branch)}.")
                    return render_template("login.html", role=want, sel_dept=dept, sel_branch=branch, demo_creds=demo_creds)
                prev_lang = session.get("lang")
                user_lang = (u["lang"] if u and "lang" in u.keys() and u["lang"] else None) or prev_lang or "English"
                session.clear()
                session.update(uid=u["id"], role=u["role"], name=u["name"], lang=user_lang, dept=u_dept, branch=u_branch)
                if u["role"] == "student":
                    return redirect("/student")
                return redirect("/parent" if u["role"] == "parent" else "/staff")
            else:
                prev_lang = session.get("lang")
                user_lang = (u["lang"] if u and "lang" in u.keys() and u["lang"] else None) or prev_lang or "English"
                session.clear()
                session.update(uid=u["id"], role=u["role"], name=u["name"], lang=user_lang, dept=dept, branch=branch, scope_chosen=False)
                return redirect("/admin/choose-department")
        flash(tr("Login failed. Check the email and password, and make sure you chose the right role.", cur_l))
        return render_template("login.html", role=want, sel_dept=dept, sel_branch=branch, demo_creds=demo_creds)
    return render_template("login.html", role=want, sel_dept=sel_dept, sel_branch=sel_branch, demo_creds=demo_creds)
@app.route("/logout")
def logout(): session.clear(); return redirect("/")

FORMS = {"attendance": ("attendance", ["student_id", "date", "present"]), "marks": ("marks", ["student_id", "subject", "exam", "score"]),
         "submissions": ("submissions", ["student_id", "title", "days_late"]), "announcements": ("announcements", ["title", "body"])}
@app.route("/add/<kind>", methods=["POST"])
@need("admin", "faculty")
def add(kind):
    d, b = cur_scope()
    t, cols = FORMS[kind]; vals = [request.form[c] for c in cols]
    if kind == "announcements":
        cols, vals = ["sem", "dept", "branch"] + cols, [cur_sem(), d, b] + vals
    else:
        sid_val = int(request.form["student_id"])
        s = q("select sem, dept, branch from students where id=%s", (sid_val,), True)
        if not s or s["sem"] not in allowed_sems() or (s["dept"] or "CSE") != d or (s["branch"] or "") != b:
            flash("You do not have access to that student or semester."); return redirect("/staff")
        vals[0] = sid_val
    if kind == "attendance":
        vals[2] = int(vals[2])
        cols, vals = cols + ["marked_by", "subject"], vals + [session["name"], ""]
        run(
            "insert into attendance(student_id,date,present,marked_by,subject) values(%s,%s,%s,%s,%s) "
            "on conflict (student_id, date, subject) do update set present=excluded.present, marked_by=excluded.marked_by",
            vals
        )
    elif kind == "marks":
        vals[3] = int(vals[3])
        run("delete from marks where student_id=%s and subject=%s and exam=%s", (vals[0], vals[1], vals[2]))
        run(f"insert into {t} ({','.join(cols)}) values ({','.join(['%s'] * len(cols))})", vals)
    elif kind == "submissions":
        vals[2] = int(vals[2])
        run(f"insert into {t} ({','.join(cols)}) values ({','.join(['%s'] * len(cols))})", vals)
    else:
        run(f"insert into {t} ({','.join(cols)}) values ({','.join(['%s'] * len(cols))})", vals)
    flash("Saved."); return redirect("/staff")

@app.route("/alerts", methods=["POST"])
@need("admin", "faculty")
@advisor
def send_alerts():
    ch, n = request.form["channel"], 0
    d, b = cur_scope()
    st_list = q("select * from students where sem=%s and dept=%s and branch=%s", (cur_sem(), d, b))
    amap = analyse_batch(st_list)
    for s in st_list:
        a = amap[s["id"]]
        if a["risk"]:
            ps = q("select id, phone from users where student_id=%s and role='parent'", (s["id"],))
            msg = f"Early-intervention alert: {s['name']} is at risk. Attendance {a['att']}%, predicted final score {a['pred']}/100. Please contact the faculty."
            for p in ps:
                r = alerts.deliver(p["phone"], msg, ch, [s["name"], str(a["att"]), str(a["pred"])])
                run("insert into sms_log(student_id,parent_id,phone,channel,message,status,provider,ref,error,sent_by) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (s["id"], p["id"], p["phone"], ch, msg, r["status"], r["provider"], r["ref"], r["error"], session.get("name") or "Staff"))
                run("insert into alerts(student_id,channel,message,status) values(%s,%s,%s,%s)",
                    (s["id"], ch, msg, r["status"]))
            n += 1
    flash(f"{n} alert(s) sent to parents of at-risk students. See them in SMS & WhatsApp Center."); return redirect("/sms")

@app.route("/portal-alert", methods=["POST"])
@need("admin", "faculty")
def send_portal_alerts():
    """Send in-portal notifications to parents of all at-risk students in this semester."""
    ref = request.referrer or "/students"
    if not adv_ok() and session.get("role") != "admin":
        flash("Only this semester's class advisor or admin can send bulk alerts.")
        return redirect(ref)
    sem = cur_sem(); d, b = cur_scope(); n = 0
    st_list = q("select * from students where sem=%s and dept=%s and branch=%s", (sem, d, b))
    amap = analyse_batch(st_list)
    for s in st_list:
        a = amap[s["id"]]
        if a["risk"]:
            reasons = "; ".join(a["why"]) if a["why"] else "Low predicted score"
            msg = (f"\U0001f6a8 Portal Alert from {session.get('name','Faculty')}: "
                   f"{s['name']} needs attention. "
                   f"Attendance {a['att']}%, avg CIE {a['avg']}/25, "
                   f"predicted final score {a['pred']}/100. "
                   f"Reason: {reasons}. Please contact the class advisor.")
            run("insert into alerts(student_id,channel,message,status) values(%s,%s,%s,%s)",
                (s["id"], "portal", msg, "delivered"))
            n += 1
    flash(f"\u2705 Portal alert successfully sent to {n} at-risk parent portal(s).")
    return redirect(ref)

@app.route("/portal-alert/<int:sid>", methods=["POST"])
@need("admin", "faculty")
def send_single_portal_alert(sid):
    """Send in-portal notification to the parent of a specific at-risk student."""
    ref = request.referrer or "/students"
    d, b = cur_scope()
    s = q("select * from students where id=%s and dept=%s and branch=%s", (sid, d, b), True)
    if not s:
        flash("Student not found.")
        return redirect(ref)
    a = analyse(s)
    reasons = "; ".join(a["why"]) if a["why"] else "Academic performance review"
    msg = (f"\U0001f6a8 Portal Alert from {session.get('name','Faculty')}: "
           f"{s['name']} needs attention. "
           f"Attendance {a['att']}%, avg CIE {a['avg']}/25, "
           f"predicted final score {a['pred']}/100. "
           f"Reason: {reasons}. Please contact the faculty/advisor.")
    run("insert into alerts(student_id,channel,message,status) values(%s,%s,%s,%s)",
        (s["id"], "portal", msg, "delivered"))
    flash(f"\u2705 Portal alert sent to {s['name']}'s parent portal.")
    return redirect(ref)

import extra, portal_ai, ai2, sms_center
extra.register(app, db, q, run, analyse, need, advisor, adv_ok, can_adv, cur_sem, cur_scope)
portal_ai.register(app, q, run, analyse, need, THRESH, cur_sem, cur_scope)
ai2.register(app, q, analyse, need, THRESH, allowed_sems, cur_sem, run, cur_scope)
sms_center.register(app, db, q, run, analyse, need, advisor, adv_ok, cur_sem, THRESH, cur_scope)

if __name__ == "__main__":
    migrate()
    app.run(debug=True, use_reloader=False)
