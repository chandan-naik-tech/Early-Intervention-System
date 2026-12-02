import csv, io, datetime as dt_mod
from flask import request, redirect, render_template, session, flash, Response, jsonify
from werkzeug.security import generate_password_hash as h
import pgdb
ordn = lambda n: f"{n}{'st' if n == 1 else 'nd' if n == 2 else 'rd' if n == 3 else 'th'} Sem"

# Standard, visually distinctive and accessible subject palette
SUBJECT_PALETTE = {
    "Break": "#ffd166",
    "Lunch": "#5b3a9d",
    "SE": "#7c3aed",
    "Software Engineering": "#7c3aed",
    "TOC": "#b91c1c",
    "Theory of Computation": "#b91c1c",
    "CN": "#20639b",
    "Computer Networks": "#20639b",
    "CN Lab": "#1e40af",
    "CN-Lab": "#1e40af",
    "Computer Networks Lab": "#1e40af",
    "Networks Lab": "#1e40af",
    "EVS": "#059669",
    "Environmental Studies": "#059669",
    "Environmental Science": "#059669",
    "RM": "#c2410c",
    "Research Methodology": "#c2410c",
    "CV": "#0891b2",
    "Computer Vision": "#0891b2",
    "DV lab": "#be185d",
    "DV Lab": "#be185d",
    "Data Visualization Lab": "#be185d",
    "Data Visualization": "#be185d",
    "OS": "#4a6fa5",
    "Operating Systems": "#4a6fa5",
    "DBMS": "#b87800",
    "Database Management Systems": "#b87800",
    "Maths": "#d64550",
    "Mathematics": "#d64550",
    "Physics": "#8c1d2b",
    "AI": "#6f42c1",
    "AI / ML": "#6f42c1",
    "AIML": "#6f42c1",
    "ML": "#6f42c1",
    "Machine Learning": "#6f42c1",
    "Artificial Intelligence": "#6f42c1",
    "WT": "#059669",
    "Web Tech": "#059669",
    "Web Technologies": "#059669",
    "Python": "#2563eb",
    "Java": "#ea580c",
    "DSA": "#0284c7",
    "Data Structures": "#0284c7",
    "Chemistry": "#2d7f5e",
    "Biology": "#1b7a82",
    "Cloud Computing": "#0284c7",
    "Cyber Security": "#991b1b",
}

FALLBACK_PALETTE = [
    "#7c3aed", "#b91c1c", "#20639b", "#059669", "#c2410c",
    "#0891b2", "#be185d", "#1e40af", "#4a6fa5", "#ea580c",
    "#6f42c1", "#b87800", "#d64550", "#0284c7", "#3b82f6",
    "#15803d", "#9333ea", "#a16207", "#4338ca", "#0e7490"
]

def build_subject_colors(rows):
    colors = {}
    used_colors = set()
    distinct_subs = []
    for r in rows:
        s = r["subject"] if isinstance(r, dict) else (r["subject"] if hasattr(r, "__getitem__") else "")
        if s and s not in distinct_subs:
            distinct_subs.append(s)

    # 1. Match against known palette (case-insensitive fallback)
    for s in distinct_subs:
        s_clean = s.strip()
        matched = None
        if s_clean in SUBJECT_PALETTE:
            matched = SUBJECT_PALETTE[s_clean]
        else:
            for k, col in SUBJECT_PALETTE.items():
                if k.lower() == s_clean.lower():
                    matched = col
                    break
        if matched:
            colors[s] = matched
            if s not in ("Break", "Lunch"):
                used_colors.add(matched)

    # 2. Pick unused distinct colors for any unmapped custom subjects
    for s in distinct_subs:
        if s not in colors:
            available = [c for c in FALLBACK_PALETTE if c not in used_colors]
            if available:
                chosen = available[0]
            else:
                h = sum(ord(ch) for ch in s)
                chosen = FALLBACK_PALETTE[h % len(FALLBACK_PALETTE)]
            colors[s] = chosen
            used_colors.add(chosen)

    return colors

def _subject_color(sub):
    color = SUBJECT_PALETTE.get(sub, None)
    if not color:
        sub_low = sub.lower()
        for k, c in SUBJECT_PALETTE.items():
            if k.lower() == sub_low:
                return c
        color = FALLBACK_PALETTE[sum(ord(ch) for ch in sub) % len(FALLBACK_PALETTE)]
    return color


def _build_academics_rows(subjects, marks_by_sub, att_by_sub):
    gen_att = att_by_sub.get("", None)
    results = []
    for item in subjects:
        sub = item["subject"]
        fac = item["faculty"]
        is_lab = "lab" in sub.lower()
        sub_key = sub.strip().lower()

        marks_rows = marks_by_sub.get(sub_key, [])
        att = att_by_sub.get(sub_key, None)
        total_classes = int(att["total"] if (att and att["total"]) else (gen_att["total"] if (gen_att and gen_att["total"]) else 1))
        attended = int(att["attended"] if (att and att["attended"] is not None) else (gen_att["attended"] if (gen_att and gen_att["attended"] is not None) else 1))
        att_pct = round(attended * 100.0 / total_classes, 1) if total_classes > 0 else 100.0
        color = _subject_color(sub)

        if is_lab:
            int_lab = None
            ext_lab = None
            for m in marks_rows:
                e = (m["exam"] or "").strip().lower()
                if "int" in e and "lab" in e:
                    int_lab = m["score"]
                elif "ext" in e and "lab" in e:
                    ext_lab = m["score"]
            results.append({
                "subject": sub,
                "faculty": fac,
                "color": color,
                "is_lab": True,
                "internal_lab_exam": int_lab,
                "external_lab_exam": ext_lab,
                "lab_status": "Completed" if (int_lab is not None and ext_lab is not None) else "Not yet taken",
                "lab_note": "Held at end of semester (100 Marks)",
                "attended": attended,
                "total_classes": total_classes,
                "att_pct": att_pct,
            })
        else:
            ia1 = ia2 = assignment = sem_exam = None
            for m in marks_rows:
                e = (m["exam"] or "").strip().lower()
                if "1" in e and "internal" in e:
                    ia1 = m["score"]
                elif "2" in e and "internal" in e:
                    ia2 = m["score"]
                elif "assign" in e or "asg" in e:
                    assignment = m["score"]
                elif "sem" in e or "final" in e or "external" in e or "see" in e:
                    sem_exam = m["score"]

            scores = [v for v in (ia1, ia2, assignment) if v is not None]
            avg_score = round(sum(scores) / len(scores), 1) if scores else None
            total_score = sum(scores) if scores else None
            results.append({
                "subject": sub,
                "faculty": fac,
                "color": color,
                "is_lab": False,
                "ia1": ia1,
                "ia2": ia2,
                "assignment": assignment,
                "avg_score": avg_score,
                "total_score": total_score,
                "attended": attended,
                "total_classes": total_classes,
                "att_pct": att_pct,
                "sem_exam": sem_exam if sem_exam is not None else "Not yet completed",
                "sem_exam_note": "Held in January" if sem_exam is None else "",
            })
    return results


def get_student_academics(q, student_id, sem):
    """
    Returns full subject-wise academic breakdown for a student separated into:
    - Theory courses: 1st Internal (25), 2nd Internal (25), Assignment (25), Sem Exam ('Not yet completed · Held in January')
    - Laboratory practical courses: Internal Lab Exam (100), External Lab Exam (100) ('Not yet taken · Held at end of semester')
    """
    st_info = q("select dept, branch from students where id=%s", (student_id,), True)
    st_dept = (st_info["dept"] if st_info and st_info["dept"] else "CSE")
    st_branch = (st_info["branch"] if st_info and st_info["branch"] is not None else "")
    tt_rows = q("select distinct subject, faculty from timetable where sem=%s and dept=%s and branch=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, st_dept, st_branch))
    subjects = []
    seen = set()
    for r in tt_rows:
        s = r["subject"]
        if s not in seen:
            seen.add(s)
            subjects.append({"subject": s, "faculty": r["faculty"] or "Faculty"})

    all_marks = q("select subject, exam, score from marks where student_id=%s", (student_id,))
    if not subjects:
        for m in all_marks:
            s = (m["subject"] or "").strip()
            if s and s not in seen:
                seen.add(s)
                subjects.append({"subject": s, "faculty": "Faculty"})

    marks_by_sub = {}
    for m in all_marks:
        marks_by_sub.setdefault((m["subject"] or "").strip().lower(), []).append(m)

    att_summary = q("select subject, count(*) total, sum(present) attended from attendance where student_id=%s group by subject", (student_id,))
    att_by_sub = {((r["subject"] or "").strip().lower()): r for r in att_summary}
    return _build_academics_rows(subjects, marks_by_sub, att_by_sub)


def get_all_students_academics(q, students, sem, dept, branch):
    """Batch version of get_student_academics for all students in a semester (3 DB queries total)."""
    sids = [s["id"] for s in students]
    if not sids:
        return {}
    tt_rows = q("select distinct subject, faculty from timetable where sem=%s and dept=%s and branch=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, dept, branch))
    subjects = []
    seen = set()
    for r in tt_rows:
        s = r["subject"]
        if s not in seen:
            seen.add(s)
            subjects.append({"subject": s, "faculty": r["faculty"] or "Faculty"})

    all_marks = q("select student_id, subject, exam, score from marks where student_id = any(%s)", (sids,))
    marks_by_stu = {}
    for m in all_marks:
        marks_by_stu.setdefault(m["student_id"], {}).setdefault((m["subject"] or "").strip().lower(), []).append(m)

    att_rows = q("select student_id, subject, count(*) total, sum(present) attended from attendance where student_id = any(%s) group by student_id, subject", (sids,))
    att_by_stu = {}
    for r in att_rows:
        att_by_stu.setdefault(r["student_id"], {})[(r["subject"] or "").strip().lower()] = r

    out = {}
    for st in students:
        st_id = st["id"]
        st_subs = subjects
        if not st_subs:
            st_seen = set()
            st_subs = []
            for m in all_marks:
                if m["student_id"] == st_id:
                    s = (m["subject"] or "").strip()
                    if s and s not in st_seen:
                        st_seen.add(s)
                        st_subs.append({"subject": s, "faculty": "Faculty"})
        out[st_id] = _build_academics_rows(st_subs, marks_by_stu.get(st_id, {}), att_by_stu.get(st_id, {}))
    return out

def register(app, db, q, run, analyse, need, advisor, adv_ok, can_adv, cur_sem, cur_scope):
    ALL, VIEWERS, STAFF = ("parent", "student", "admin", "faculty"), ("parent", "student"), ("admin", "faculty")
    def sid(): return q("select student_id v from users where id=%s", (session["uid"],), True)["v"]
    def like(sem): return f"%,{sem},%"
    def add_user(name, email, pw, role, phone=None, lang=None, student=None, subject=None, sems="", dept="CSE", branch="AIML/DS"):
        stu_id = int(student) if student not in (None, "") else None
        cur = db().execute("insert into users(name,email,password,plain,role,phone,lang,student_id,subject,sems,dept,branch) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                           (name, email.strip().lower(), h(pw), pw, role, phone, lang, stu_id, subject, sems, dept, branch))
        uid = cur.fetchone()["id"]
        db().commit()
        return uid
    def clean(s): return ",".join(sorted({x.strip() for x in s.split(",") if x.strip().isdigit() and 1 <= int(x) <= 8}))

    def t12_str(t):
        try:
            h, m = str(t).split(":")[:2]; h = int(h)
            return f"{(h % 12) or 12}:{m} {'AM' if h < 12 else 'PM'}"
        except Exception: return str(t)

    def norm_time(t):
        if not t: return t
        try:
            parts = str(t).strip().split(":")
            if len(parts) >= 2:
                return f"{int(parts[0]):02d}:{int(parts[1]):02d}"
        except Exception:
            pass
        return str(t).strip()

    @app.route("/timetable", methods=["GET", "POST"])
    @need(*ALL)
    def timetable():
        sem = cur_sem()
        dept, branch = cur_scope()
        if request.method == "POST":
            if adv_ok():
                d = request.form.get("day", "").strip()
                t = norm_time(request.form.get("time", "").strip())
                s = request.form.get("subject", "").strip()
                f = request.form.get("faculty", "").strip()
                if not (d and t and s):
                    flash("Please provide Day, Time, and Subject.")
                elif d == "All":
                    for day_name in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat"):
                        run("delete from timetable where sem=%s and dept=%s and branch=%s and day=%s and time=%s", (sem, dept, branch, day_name, t))
                        run("insert into timetable(sem,day,time,subject,faculty,dept,branch) values(%s,%s,%s,%s,%s,%s,%s)", (sem, day_name, t, s, f, dept, branch))
                    flash(f"Slot '{s}' ({f}) added across all days (Mon-Sat) at {t12_str(t)}.")
                else:
                    run("delete from timetable where sem=%s and dept=%s and branch=%s and day=%s and time=%s", (sem, dept, branch, d, t))
                    run("insert into timetable(sem,day,time,subject,faculty,dept,branch) values(%s,%s,%s,%s,%s,%s,%s)", (sem, d, t, s, f, dept, branch))
                    flash(f"Slot '{s}' ({f}) added for {d} at {t12_str(t)}.")
            else: flash("Only this semester's class advisor or admin can change the timetable.")
            return redirect(f"/timetable?sem={sem}")

        slots_all = q("""
            select * from timetable 
            where sem=%s and dept=%s and branch=%s and subject not in ('Break', 'Lunch') 
            order by case day when 'Mon' then 1 when 'Tue' then 2 when 'Wed' then 3 when 'Thu' then 4 when 'Fri' then 5 when 'Sat' then 6 else 7 end, time
        """, (sem, dept, branch))
        
        distinct_subjects = [r["subject"] for r in q("select distinct subject from timetable where sem=%s and dept=%s and branch=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, dept, branch))]
        rows = q("select * from timetable where sem=%s and dept=%s and branch=%s order by id", (sem, dept, branch))
        subject_colors = build_subject_colors(rows)

        return render_template("timetable.html",
                               rows=rows,
                               slots_all=slots_all,
                               distinct_subjects=distinct_subjects,
                               subject_colors=subject_colors,
                               brk=(q("select time v from timetable where sem=%s and dept=%s and branch=%s and subject='Break'", (sem, dept, branch), True) or {"v": ""})["v"],
                               lun=(q("select time v from timetable where sem=%s and dept=%s and branch=%s and subject='Lunch'", (sem, dept, branch), True) or {"v": ""})["v"],
                               fac=q("select name from users where role='faculty' and dept=%s and branch=%s order by name", (dept, branch)))

    @app.route("/timetable/breaks", methods=["POST"])
    @need(*STAFF)
    def set_breaks():
        sem = cur_sem(); dept, branch = cur_scope()
        if not adv_ok(): flash("Only this semester's class advisor or admin can change the timetable."); return redirect(f"/timetable?sem={sem}")
        run("delete from timetable where sem=%s and dept=%s and branch=%s and subject in ('Break','Lunch')", (sem, dept, branch))
        for nm in ("Break", "Lunch"):
            t = request.form.get(nm.lower(), "").strip()
            for d in (("Mon", "Tue", "Wed", "Thu", "Fri", "Sat") if t else ()): db().execute("insert into timetable(sem,day,time,subject,faculty,dept,branch) values(%s,%s,%s,%s,%s,%s,%s)", (sem, d, t, nm, "", dept, branch))
        db().commit(); flash("Break and lunch times saved for the whole week."); return redirect(f"/timetable?sem={sem}")

    @app.route("/timetable/edit/<int:i>", methods=["POST"])
    @need(*STAFF)
    def edit_slot(i):
        dept, branch = cur_scope()
        r = q("select sem, subject, faculty, day, time, dept, branch from timetable where id=%s", (i,), True)
        if not r or not can_adv(r["sem"]) or (r["dept"] or "CSE") != dept or (r["branch"] or "") != branch:
            flash("Only this semester's class advisor or admin can change the timetable.")
            return redirect("/timetable")
        sem = r["sem"]
        old_subject = r["subject"]
        day = request.form.get("day", "").strip()
        time = norm_time(request.form.get("time", "").strip())
        subject = request.form.get("subject", "").strip()
        faculty = request.form.get("faculty", "").strip()
        update_all_same = request.form.get("update_all_same") == "1"

        if not (day and time and subject):
            flash("Day, time, and subject are required.")
            return redirect(f"/timetable?sem={sem}")

        if update_all_same and old_subject:
            run("update timetable set subject=%s, faculty=%s where sem=%s and dept=%s and branch=%s and subject=%s",
                (subject, faculty, sem, dept, branch, old_subject))
            run("update timetable set day=%s, time=%s where id=%s", (day, time, i))
            flash(f"Updated all slots of '{old_subject}' to '{subject}' ({faculty}) in Semester {sem}.")
        else:
            run("update timetable set day=%s, time=%s, subject=%s, faculty=%s where id=%s",
                (day, time, subject, faculty, i))
            flash(f"Slot updated to {subject} ({day} {t12_str(time)}).")
        return redirect(f"/timetable?sem={sem}")

    @app.route("/timetable/change-time", methods=["POST"])
    @need(*STAFF)
    def change_time():
        sem = cur_sem(); dept, branch = cur_scope()
        if not adv_ok():
            flash("Only this semester's class advisor or admin can change the timetable.")
            return redirect(f"/timetable?sem={sem}")
        old_time = norm_time(request.form.get("old_time", "").strip())
        new_time = norm_time(request.form.get("new_time", "").strip())
        target_day = request.form.get("day", "all").strip()

        if not old_time or not new_time:
            flash("Both current time and new time are required.")
            return redirect(f"/timetable?sem={sem}")

        if old_time == new_time:
            flash("The new time is the same as the current time.")
            return redirect(f"/timetable?sem={sem}")

        day_filter = (target_day != "all" and target_day in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat"))
        if day_filter:
            run("update timetable set time=%s where sem=%s and dept=%s and branch=%s and time=%s and day=%s",
                (new_time, sem, dept, branch, old_time, target_day))
            flash(f"Timing changed from {t12_str(old_time)} to {t12_str(new_time)} on {target_day} for Semester {sem}.")
        else:
            run("update timetable set time=%s where sem=%s and dept=%s and branch=%s and time=%s",
                (new_time, sem, dept, branch, old_time))
            flash(f"Timing changed from {t12_str(old_time)} to {t12_str(new_time)} across the whole week for Semester {sem}.")
        return redirect(f"/timetable?sem={sem}")

    @app.route("/timetable/change-subject", methods=["POST"])
    @need(*STAFF)
    def change_subject():
        sem = cur_sem(); dept, branch = cur_scope()
        if not adv_ok():
            flash("Only this semester's class advisor or admin can change the timetable.")
            return redirect(f"/timetable?sem={sem}")
        old_sub = request.form.get("old_subject", "").strip()
        new_sub = request.form.get("new_subject", "").strip()
        faculty = request.form.get("faculty", "").strip()
        target_day = request.form.get("day", "all").strip()

        if not old_sub or not new_sub:
            flash("Please choose the current subject and enter the new subject name.")
            return redirect(f"/timetable?sem={sem}")

        day_filter = (target_day != "all" and target_day in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat"))
        if faculty:
            if day_filter:
                run("update timetable set subject=%s, faculty=%s where sem=%s and dept=%s and branch=%s and subject=%s and day=%s",
                    (new_sub, faculty, sem, dept, branch, old_sub, target_day))
                flash(f"Changed '{old_sub}' to '{new_sub}' ({faculty}) on {target_day} in Semester {sem}.")
            else:
                run("update timetable set subject=%s, faculty=%s where sem=%s and dept=%s and branch=%s and subject=%s",
                    (new_sub, faculty, sem, dept, branch, old_sub))
                flash(f"Changed '{old_sub}' to '{new_sub}' ({faculty}) across the whole timetable in Semester {sem}.")
        else:
            if day_filter:
                run("update timetable set subject=%s where sem=%s and dept=%s and branch=%s and subject=%s and day=%s",
                    (new_sub, sem, dept, branch, old_sub, target_day))
                flash(f"Changed '{old_sub}' to '{new_sub}' on {target_day} in Semester {sem}.")
            else:
                run("update timetable set subject=%s where sem=%s and dept=%s and branch=%s and subject=%s",
                    (new_sub, sem, dept, branch, old_sub))
                flash(f"Changed '{old_sub}' to '{new_sub}' across the whole timetable in Semester {sem}.")
        return redirect(f"/timetable?sem={sem}")

    @app.route("/timetable/bulk-edit", methods=["POST"])
    @need(*STAFF)
    def bulk_edit_timetable():
        sem = cur_sem(); dept, branch = cur_scope()
        if not adv_ok():
            flash("Only this semester's class advisor or admin can change the timetable.")
            return redirect(f"/timetable?sem={sem}")
        slots = q("select * from timetable where sem=%s and dept=%s and branch=%s and subject not in ('Break', 'Lunch')", (sem, dept, branch))
        count = 0
        for s in slots:
            sid = s["id"]
            if request.form.get(f"delete_{sid}") == "1":
                run("delete from timetable where id=%s", (sid,))
                count += 1
                continue

            sub_key = f"subject_{sid}"
            fac_key = f"faculty_{sid}"
            day_key = f"day_{sid}"
            time_key = f"time_{sid}"

            if sub_key in request.form:
                new_sub = request.form.get(sub_key, "").strip()
                new_fac = request.form.get(fac_key, "").strip()
                new_day = request.form.get(day_key, s["day"]).strip()
                new_time = norm_time(request.form.get(time_key, s["time"]).strip())

                if new_sub and (new_sub != s["subject"] or new_fac != s["faculty"] or new_day != s["day"] or new_time != s["time"]):
                    run("update timetable set subject=%s, faculty=%s, day=%s, time=%s where id=%s",
                        (new_sub, new_fac, new_day, new_time, sid))
                    count += 1
        flash(f"Whole timetable updated successfully ({count} slot(s) modified).")
        return redirect(f"/timetable?sem={sem}")

    @app.route("/timetable/delete/<int:i>", methods=["POST"])
    @need(*STAFF)
    def del_slot(i):
        dept, branch = cur_scope()
        r = q("select sem, subject, dept, branch from timetable where id=%s", (i,), True)
        if r and can_adv(r["sem"]) and (r["dept"] or "CSE") == dept and (r["branch"] or "") == branch:
            sem = r["sem"]
            run("delete from timetable where id=%s", (i,))
            flash("Slot removed.")
            return redirect(f"/timetable?sem={sem}")
        flash("Only this semester's class advisor or admin can change the timetable.")
        return redirect("/timetable")

    @app.route("/timetable/copy-to-all", methods=["POST"])
    @need(*STAFF)
    def copy_timetable_to_all():
        sem = cur_sem(); dept, branch = cur_scope()
        if not adv_ok():
            flash("Only this semester's class advisor or admin can change the timetable.")
            return redirect(f"/timetable?sem={sem}")
        
        cur_slots = q("select day, time, subject, faculty from timetable where sem=%s and dept=%s and branch=%s order by id", (sem, dept, branch))
        if not cur_slots:
            flash(f"Semester {sem} has no timetable slots to copy.")
            return redirect(f"/timetable?sem={sem}")
        
        for s in range(1, 9):
            if s != sem:
                run("delete from timetable where sem=%s and dept=%s and branch=%s", (s, dept, branch))
                for slot in cur_slots:
                    run("insert into timetable(sem,day,time,subject,faculty,dept,branch) values(%s,%s,%s,%s,%s,%s,%s)", (s, slot["day"], slot["time"], slot["subject"], slot["faculty"], dept, branch))
        
        flash(f"Semester {sem}'s timetable successfully copied to all semesters (1 to 8).")
        return redirect(f"/timetable?sem={sem}")

    @app.route("/messages", methods=["GET", "POST"])
    @need(*ALL)
    def messages():
        P, sem = session["role"] in VIEWERS, cur_sem()
        dept, branch = cur_scope()
        if request.method == "POST":
            f = request.form
            if P:
                sender_label = "Student" if session["role"] == "student" else "Parent"
                v = (sid(), session["uid"], sender_label, f["body"], int(f["faculty_id"]))
            else:
                pid_val = int(f["parent_id"])
                pu = q("select student_id v from users where id=%s and role in ('parent','student')", (pid_val,), True)
                v = (pu["v"], pid_val, session["name"], f["body"], session["uid"])
            run("insert into messages(student_id,parent_id,sender,body,faculty_id) values(%s,%s,%s,%s,%s)", v); flash("Message sent."); return redirect("/messages")
        base = "select m.id mid, m.*, s.name, f.name fname from messages m join students s on s.id=m.student_id left join users f on f.id=m.faculty_id"
        if P: rows = q(base + " where m.parent_id=%s order by m.id", (session["uid"],))
        elif session["role"] == "admin": rows = q(base + " where s.dept=%s and s.branch=%s order by m.id desc limit 40", (dept, branch))
        else: rows = q(base + " where m.faculty_id=%s and s.dept=%s and s.branch=%s order by m.id desc limit 40", (session["uid"], dept, branch))
        if P:
            sms_alerts = q("""
                select a.id, a.*, s.name sname
                from alerts a
                join students s on s.id=a.student_id
                where a.student_id=%s
                order by a.id desc limit 30
            """, (sid(),))
        else:
            sms_alerts = q("""
                select a.id, a.*, s.name sname, coalesce(u.phone, '') phone, coalesce(u.name, 'Parent') pname
                from alerts a
                join students s on s.id=a.student_id
                left join users u on u.student_id=s.id and u.role='parent'
                where s.sem=%s and s.dept=%s and s.branch=%s
                order by a.id desc limit 40
            """, (sem, dept, branch))

        return render_template("messages.html", rows=rows, sms_alerts=sms_alerts,
            parents=q("select u.id, u.name, u.email, u.role from users u join students s on s.id=u.student_id where u.role in ('parent','student') and s.sem=%s and s.dept=%s and s.branch=%s order by u.role, u.name", (sem, dept, branch)),
            faculty=q("select id, name, subject, is_advisor, adv_sem from users where role='faculty' and dept=%s and branch=%s and (',' || sems || ',') like %s order by is_advisor desc, name", (dept, branch, like(sem))))

    @app.route("/leave", methods=["GET", "POST"])
    @need(*ALL)
    def leave():
        P = session["role"] in VIEWERS
        dept, branch = cur_scope()
        if request.method == "POST" and P:
            run("insert into leaves(student_id,reason,from_date,to_date) values(%s,%s,%s,%s)", (sid(), request.form["reason"], request.form["from_date"], request.form["to_date"])); flash("Leave request sent."); return redirect("/leave")
        base = "select l.*, s.name from leaves l join students s on s.id=l.student_id"
        return render_template("leave.html", rows=q(base + " where l.student_id=%s order by l.id desc", (sid(),)) if P else q(base + " where s.sem=%s and s.dept=%s and s.branch=%s order by l.id desc", (cur_sem(), dept, branch)))

    @app.route("/leave/<int:i>/<st>", methods=["POST"])
    @need(*STAFF)
    def leave_set(i, st):
        dept, branch = cur_scope()
        l = q("select l.id, s.sem, s.dept, s.branch from leaves l join students s on s.id=l.student_id where l.id=%s", (i,), True)
        if st in ("Approved", "Rejected") and l and can_adv(l["sem"]) and (l["dept"] or "CSE") == dept and (l["branch"] or "") == branch:
            run("update leaves set status=%s, reviewed_by=%s, reviewed_on=to_char(current_timestamp, 'YYYY-MM-DD HH24:MI:SS') where id=%s", (st, session["name"], i))
            now = q("select status from leaves where id=%s", (i,), True)["status"]; flash(f"Leave request #{i} is now {now} in the database (reviewed by {session['name']}).")
        else: flash("Only the class advisor of that semester or admin can review this request.")
        return redirect("/leave")

    @app.route("/attendance", methods=["GET", "POST"])
    @need(*STAFF)
    def attendance():
        sem = cur_sem()
        dept, branch = cur_scope()
        d = request.values.get("date") or dt_mod.date.today().isoformat()
        st = q("select * from students where sem=%s and dept=%s and branch=%s", (sem, dept, branch))

        # Fetch logged-in user details to get corresponding subject
        u = q("select * from users where id=%s", (session["uid"],), True)
        my_subject = (u["subject"] if u and "subject" in u.keys() and u["subject"] else "").strip()

        # Timetable subjects for this semester
        sem_subs = [r["subject"] for r in q("select distinct subject from timetable where sem=%s and dept=%s and branch=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, dept, branch))]

        # Determine allowed subjects:
        # Admin can view/take attendance for any subject in the semester
        if session.get("role") == "admin":
            subjects = list(sem_subs)
            if not subjects:
                subjects = [r["subject"] for r in q("select distinct subject from timetable where dept=%s and branch=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (dept, branch))]
            if not subjects:
                subjects = ["General"]
        else:
            # Faculty or Advisor: ONLY allowed their own assigned subject(s)
            fac_tt_subs = [r["subject"] for r in q("select distinct subject from timetable where sem=%s and dept=%s and branch=%s and faculty=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, dept, branch, session["name"]))]
            subjects = []
            if my_subject:
                subjects.append(my_subject)
            for s in fac_tt_subs:
                if s not in subjects:
                    subjects.append(s)
            if not subjects:
                subjects = [my_subject] if my_subject else ["General"]

        # Current selected subject (enforce faculty's own subject)
        req_subj = request.values.get("subject", "").strip()
        subj = req_subj if (req_subj and req_subj in subjects) else subjects[0]

        if request.method == "POST":
            # Security check: faculty cannot mark attendance for another teacher's subject
            form_subj = request.form.get("subject", subj).strip()
            if session.get("role") != "admin" and form_subj not in subjects:
                flash(f"You only have permission to take attendance for your assigned subject: {', '.join(subjects)}.")
                return redirect(f"/attendance?sem={sem}")
            subj = form_subj

            att_rows = [(s["id"], d, int(request.form.get(f"s{s['id']}") == "1"), session["name"], subj) for s in st]
            if att_rows:
                db().executemany(
                    "insert into attendance(student_id,date,present,marked_by,subject) values(%s,%s,%s,%s,%s) "
                    "on conflict (student_id, date, subject) do update set present=excluded.present, marked_by=excluded.marked_by",
                    att_rows
                )
                db().commit()
            flash(f"Attendance for {subj} saved for {d}. Parents and students can see it now.")
            return redirect(f"/attendance?date={d}&subject={subj}&sem={sem}")

        # Load existing attendance for this date and subject
        cur_rows = q("select a.student_id, a.present from attendance a join students s on s.id=a.student_id where a.date=%s and a.subject=%s and s.sem=%s and s.dept=%s and s.branch=%s", (d, subj, sem, dept, branch))
        if not cur_rows:
            cur_rows = q("select a.student_id, a.present from attendance a join students s on s.id=a.student_id where a.date=%s and (a.subject is null or a.subject='') and s.sem=%s and s.dept=%s and s.branch=%s", (d, sem, dept, branch))
        cur = {r["student_id"]: r["present"] for r in cur_rows}

        return render_template("attendance.html", d=d, rows=st, cur=cur, subj=subj, my_subject=my_subject, subjects=subjects, user_info=u, sem=sem)

    @app.route("/students")
    @need(*STAFF)
    def students():
        sem = cur_sem(); dept, branch = cur_scope()
        st = q("""
            select s.*,
                   u.id as pid, u.email as pemail, u.plain as pplain, u.phone as pphone, u.lang as plang,
                   su.id as suid, su.email as semail, su.plain as splain
            from students s
            left join users u on u.id = (select id from users where student_id=s.id and role='parent' order by id limit 1)
            left join users su on su.id = (select id from users where student_id=s.id and role='student' order by id limit 1)
            where s.sem = %s and s.dept = %s and s.branch = %s
            order by s.roll
        """, (sem, dept, branch))
        amap = analyse.batch(st)
        return render_template("students.html", rows=[(s, amap[s["id"]]) for s in st], sem=sem)

    @app.route("/students/add", methods=["POST"])
    @need(*STAFF)
    def add_student():
        f = request.form; dept, branch = cur_scope()
        try: sem = int(f["sem"])
        except (ValueError, TypeError, KeyError): sem = cur_sem()
        if not can_adv(sem):
            flash("Only this semester's class advisor or admin can add students.")
            return redirect(f"/students?sem={sem}")
        try:
            name = f["name"].strip()
            roll = f["roll"].strip()
            usn = f.get("usn", "").strip() or roll
            cur = db().execute("insert into students(name,roll,usn,class,sem,dept,branch) values(%s,%s,%s,%s,%s,%s,%s) returning id",
                               (name, roll, usn, ordn(sem) + " B.E", sem, dept, branch))
            sid_new = cur.fetchone()["id"]
            add_user(f"Parent of {name}", f["email"].strip().lower(), f["password"], "parent",
                     f["phone"].strip(), f.get("lang", "English"), sid_new, dept=dept, branch=branch)
            stu_email = (f.get("student_email") or "").strip().lower() or f"{usn.lower()}@student.edu"
            stu_pw = (f.get("student_password") or "").strip() or usn.lower()
            if not q("select 1 from users where lower(email)=%s", (stu_email,), True):
                add_user(name, stu_email, stu_pw, "student", f["phone"].strip(), f.get("lang", "English"), sid_new, dept=dept, branch=branch)
            flash("Student, student login, and parent login created.")
        except pgdb.IntegrityError:
            db().rollback(); flash("That email is already in use.")
        return redirect(f"/students?sem={sem}")

    @app.route("/students/edit/<int:i>", methods=["POST"])
    @need(*STAFF)
    def edit_student(i):
        dept, branch = cur_scope()
        s = q("select * from students where id=%s and dept=%s and branch=%s", (i, dept, branch), True)
        if not s: flash("Student not found."); return redirect("/students")
        if not can_adv(s["sem"]):
            flash("Only this semester's class advisor or admin can edit this student."); return redirect(f"/students?sem={s['sem']}")
        f = request.form; name = f.get("name", "").strip(); roll = f.get("roll", "").strip()
        usn = f.get("usn", "").strip() or (s["usn"] if "usn" in s.keys() else "") or roll
        try: new_sem = int(f.get("sem", s["sem"]))
        except (ValueError, TypeError): new_sem = s["sem"]
        if session.get("role") != "admin" and new_sem != s["sem"] and not can_adv(new_sem):
            flash("Class advisors can only assign students to their advised semester."); new_sem = s["sem"]
        email = f.get("email", "").strip().lower(); phone = f.get("phone", "").strip()
        password = f.get("password", "").strip(); lang = f.get("lang", "").strip() or "English"
        stu_email = f.get("student_email", "").strip().lower()
        stu_password = f.get("student_password", "").strip()
        try:
            new_class = ordn(new_sem) + " B.E"
            run("update students set name=%s, roll=%s, usn=%s, sem=%s, class=%s where id=%s", (name, roll, usn, new_sem, new_class, i))
            pu = q("select * from users where student_id=%s and role='parent' order by id limit 1", (i,), True)
            if pu:
                pname = f"Parent of {name}" if (not pu["name"] or pu["name"].startswith("Parent of ")) else pu["name"]
                if password:
                    run("update users set name=%s, email=%s, phone=%s, lang=%s, password=%s, plain=%s where id=%s",
                        (pname, email, phone, lang, h(password), password, pu["id"]))
                else:
                    run("update users set name=%s, email=%s, phone=%s, lang=%s where id=%s",
                        (pname, email, phone, lang, pu["id"]))
            elif email:
                pw = password or "parent123"
                add_user(f"Parent of {name}", email, pw, "parent", phone=phone, lang=lang, student=i, dept=dept, branch=branch)
            su = q("select * from users where student_id=%s and role='student' order by id limit 1", (i,), True)
            if su:
                new_su_email = stu_email or su["email"]
                if stu_password:
                    run("update users set name=%s, email=%s, phone=%s, lang=%s, password=%s, plain=%s where id=%s",
                        (name, new_su_email, phone, lang, h(stu_password), stu_password, su["id"]))
                else:
                    run("update users set name=%s, email=%s, phone=%s, lang=%s where id=%s",
                        (name, new_su_email, phone, lang, su["id"]))
            elif stu_email:
                add_user(name, stu_email, stu_password or usn.lower(), "student", phone=phone, lang=lang, student=i, dept=dept, branch=branch)
            flash(f"Student details for {name} updated.")
        except pgdb.IntegrityError:
            db().rollback(); flash("That email is already in use by another account.")
        return redirect(f"/students?sem={new_sem}")

    @app.route("/students/delete/<int:i>", methods=["POST"])
    @need(*STAFF)
    def del_student(i):
        dept, branch = cur_scope()
        s = q("select sem from students where id=%s and dept=%s and branch=%s", (i, dept, branch), True)
        if not s or not can_adv(s["sem"]):
            flash("Only this semester's class advisor or admin can remove this student."); return redirect("/students")
        sem = s["sem"]
        for t in ("attendance", "marks", "submissions", "alerts", "messages", "leaves", "sms_log"): run(f"delete from {t} where student_id=%s", (i,))
        run("delete from users where student_id=%s", (i,)); run("delete from students where id=%s", (i,)); flash("Student removed."); return redirect(f"/students?sem={sem}")

    @app.route("/api/students/<int:i>")
    @need(*STAFF)
    def api_get_student(i):
        dept, branch = cur_scope()
        s = q("""
            select s.*, u.id as pid, u.email as pemail, u.plain as pplain, u.phone as pphone, u.lang as plang,
                   su.email as semail, su.plain as splain
            from students s
            left join users u on u.id = (select id from users where student_id=s.id and role='parent' order by id limit 1)
            left join users su on su.id = (select id from users where student_id=s.id and role='student' order by id limit 1)
            where s.id = %s and s.dept = %s and s.branch = %s
        """, (i, dept, branch), True)
        if not s or not can_adv(s["sem"]): return {"error": "Unauthorized or not found"}, 403
        return {"id": s["id"], "name": s["name"], "roll": s["roll"], "usn": (s["usn"] if "usn" in s.keys() else "") or "", "sem": s["sem"], "class": s["class"],
                "email": s["pemail"] or "", "phone": s["pphone"] or "", "password": s["pplain"] or "", "lang": s["plang"] or "English",
                "student_email": s["semail"] or "", "student_password": s["splain"] or ""}

    @app.route("/users")
    @need("admin")
    def users():
        dept, branch = cur_scope()
        rows = q(
            "select u.*, s.name sname, s.sem ssem from users u left join students s on s.id=u.student_id "
            "where u.role='admin' or (u.dept=%s and u.branch=%s) order by u.role, u.id",
            (dept, branch)
        )
        st_list = q("select * from students where dept=%s and branch=%s order by sem, name", (dept, branch))
        return render_template("users.html", rows=rows, students=st_list)

    @app.route("/users/add", methods=["POST"])
    @need("admin")
    def add_faculty():
        f = request.form; dept, branch = cur_scope()
        try: add_user(f["name"], f["email"], f["password"], "faculty", subject=f["subject"], sems=clean(f["sems"]), dept=dept, branch=branch); flash("Faculty account created.")
        except pgdb.IntegrityError: db().rollback(); flash("That email is already in use.")
        return redirect("/users")

    @app.route("/users/addparent", methods=["POST"])
    @need("admin")
    def add_parent():
        f = request.form; dept, branch = cur_scope()
        st = q("select dept, branch from students where id=%s", (int(f["student_id"]),), True)
        sd, sb = (st["dept"], st["branch"]) if st else (dept, branch)
        try: add_user(f["name"], f["email"], f["password"], "parent", f["phone"], f["lang"], f["student_id"], dept=sd, branch=sb); flash("Parent login created.")
        except pgdb.IntegrityError: db().rollback(); flash("That email is already in use.")
        return redirect("/users")

    @app.route("/users/addstudent", methods=["POST"])
    @need("admin")
    def add_student_user():
        f = request.form; dept, branch = cur_scope()
        st = q("select dept, branch from students where id=%s", (int(f["student_id"]),), True)
        sd, sb = (st["dept"], st["branch"]) if st else (dept, branch)
        try: add_user(f["name"], f["email"], f["password"], "student", f.get("phone", ""), f.get("lang", "English"), f["student_id"], dept=sd, branch=sb); flash("Student login created.")
        except pgdb.IntegrityError: db().rollback(); flash("That email is already in use.")
        return redirect("/users")

    @app.route("/users/save/<int:i>", methods=["POST"])
    @need("admin")
    def save_user(i):
        f = request.form; old = q("select name, role, dept, branch from users where id=%s", (i,), True); nm = f["name"].strip()
        try:
            run("update users set name=%s, email=%s, password=%s, plain=%s where id=%s", (nm, f["email"].strip().lower(), h(f["password"]), f["password"], i))
            if "sems" in f and old["role"] == "faculty": run("update users set sems=%s where id=%s", (clean(f["sems"]), i))
            if old["role"] == "faculty" and old["name"] != nm:
                run("update timetable set faculty=%s where faculty=%s and dept=%s and branch=%s", (nm, old["name"], old["dept"] or "CSE", old["branch"] or ""))
                run("update messages set sender=%s where sender=%s and faculty_id=%s", (nm, old["name"], i))
            flash("User details updated.")
        except pgdb.IntegrityError: db().rollback(); flash("That email is already in use.")
        return redirect("/users")

    @app.route("/users/advisor/<int:i>", methods=["POST"])
    @need("admin")
    def set_advisor(i):
        sem = int(request.form["sem"])
        fac = q("select dept, branch from users where id=%s and role='faculty'", (i,), True)
        if not fac:
            flash("Faculty not found."); return redirect("/users")
        fd, fb = fac["dept"] or "CSE", fac["branch"] or ""
        run("update users set is_advisor=0, adv_sem=null where dept=%s and branch=%s and (adv_sem=%s or id=%s)", (fd, fb, sem, i))
        run("update users set is_advisor=1, adv_sem=%s, sems=case when (',' || sems || ',') like %s then sems else trim(both ',' from sems || ',' || %s) end where id=%s and role='faculty'", (sem, like(sem), str(sem), i))
        flash(f"Class advisor of {ordn(sem)} changed."); return redirect("/users")

    @app.route("/users/delete/<int:i>", methods=["POST"])
    @need("admin")
    def del_faculty(i): run("delete from users where id=%s and role='faculty'", (i,)); flash("Faculty removed."); return redirect("/users")

    @app.route("/report.csv")
    @need(*STAFF)
    def report():
        dept, branch = cur_scope()
        o = io.StringIO(); w = csv.writer(o); w.writerow(["Name", "USN", "Roll", "Department", "Branch", "Semester", "Attendance %", "Avg score", "Predicted final", "Status"])
        st_list = q("select * from students where sem=%s and dept=%s and branch=%s", (cur_sem(), dept, branch))
        amap = analyse.batch(st_list)
        for s in st_list:
            a = amap[s["id"]]; w.writerow([s["name"], s["usn"] if "usn" in s.keys() else "", s["roll"], dept, branch, s["sem"], a["att"], a["avg"], a["pred"], "At risk" if a["risk"] else "On track"])
        return Response(o.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=class_report.csv"})

    @app.route("/students/export-excel")
    @need(*STAFF)
    def export_students_excel():
        from flask import send_file
        import os, config, openpyxl
        dept, branch = cur_scope()
        if dept == "CSE" and branch == "AIML/DS":
            p = os.path.join(config.BASE, "..", "students_details.xlsx")
            if not os.path.exists(p):
                p = os.path.join(config.BASE, "datasets", "students_details.xlsx")
            if os.path.exists(p):
                return send_file(p, as_attachment=True, download_name="students_details.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = (f"{dept}_{branch}".replace("/", "-") if branch else dept)[:31]
        ws.append(["Name", "USN", "Roll", "Department", "Branch", "Semester", "Parent Email", "Parent Phone", "Student Email"])
        rows_xl = q("""
            select s.*, u.email pemail, u.phone pphone, su.email semail
            from students s
            left join users u on u.id = (select id from users where student_id=s.id and role='parent' order by id limit 1)
            left join users su on su.id = (select id from users where student_id=s.id and role='student' order by id limit 1)
            where s.dept=%s and s.branch=%s
            order by s.sem, s.roll
        """, (dept, branch))
        for r in rows_xl:
            ws.append([r["name"], r["usn"] or "", r["roll"], dept, branch, r["sem"], r["pemail"] or "", r["pphone"] or "", r["semail"] or ""])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(buf, as_attachment=True, download_name=f"students_{dept}{'_' + branch.replace('/', '_') if branch else ''}.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @app.route("/academics", methods=["GET"])
    @need(*ALL)
    def academics():
        P = session.get("role") in VIEWERS
        if P:
            sid_val = sid()
            s = q("select * from students where id=%s", (sid_val,), True)
            sem = s["sem"]
            acad_data = get_student_academics(q, sid_val, sem)
            theory_courses = [c for c in acad_data if not c.get("is_lab")]
            lab_courses = [c for c in acad_data if c.get("is_lab")]
            
            tot_subs = len(acad_data)
            tot_cls = sum(r["total_classes"] for r in acad_data)
            tot_att = sum(r["attended"] for r in acad_data)
            overall_att = round(tot_att * 100.0 / tot_cls, 1) if tot_cls > 0 else 0
            
            ia1_scores = [r["ia1"] for r in theory_courses if r.get("ia1") is not None]
            ia1_avg = round(sum(ia1_scores) / len(ia1_scores), 1) if ia1_scores else None
            
            ia2_scores = [r["ia2"] for r in theory_courses if r.get("ia2") is not None]
            ia2_avg = round(sum(ia2_scores) / len(ia2_scores), 1) if ia2_scores else None
            
            asg_scores = [r["assignment"] for r in theory_courses if r.get("assignment") is not None]
            asg_avg = round(sum(asg_scores) / len(asg_scores), 1) if asg_scores else None
            
            return render_template("academics.html",
                                   is_parent=True,
                                   s=s,
                                   sem=sem,
                                   academics=acad_data,
                                   theory_courses=theory_courses,
                                   lab_courses=lab_courses,
                                   overall_att=overall_att,
                                   ia1_avg=ia1_avg,
                                   ia2_avg=ia2_avg,
                                   asg_avg=asg_avg,
                                   tot_subs=tot_subs)

        # Staff View: Faculty, Class Advisor, Admin
        sem = cur_sem(); dept, branch = cur_scope()
        u = q("select * from users where id=%s", (session["uid"],), True)
        is_admin = session.get("role") == "admin"
        is_adv = can_adv(sem)
        my_subject = (u["subject"] if u and "subject" in u.keys() and u["subject"] else "").strip()
        
        # Subjects in this semester
        sem_subs = [r["subject"] for r in q("select distinct subject from timetable where sem=%s and dept=%s and branch=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, dept, branch))]
        if not sem_subs:
            sem_subs = [r["subject"] for r in q("select distinct subject from marks where student_id in (select id from students where sem=%s and dept=%s and branch=%s) and trim(subject) != '' order by subject", (sem, dept, branch))]
        if not sem_subs and my_subject:
            sem_subs = [my_subject]

        # Allowed subjects based on role
        if is_admin or is_adv:
            allowed_subjects = list(sem_subs)
        else:
            fac_tt_subs = [r["subject"] for r in q("select distinct subject from timetable where sem=%s and dept=%s and branch=%s and faculty=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, dept, branch, session["name"]))]
            allowed_subjects = []
            if my_subject: allowed_subjects.append(my_subject)
            for s in fac_tt_subs:
                if s not in allowed_subjects: allowed_subjects.append(s)
            if not allowed_subjects:
                allowed_subjects = [my_subject] if my_subject else (sem_subs[:1] if sem_subs else ["General"])

        # Selected subject
        req_sub = request.args.get("subject", "").strip()
        if (is_admin or is_adv) and req_sub == "all":
            sel_sub = "all"
        elif req_sub in allowed_subjects:
            sel_sub = req_sub
        else:
            sel_sub = allowed_subjects[0] if allowed_subjects else ""

        sel_is_lab = ("lab" in sel_sub.lower()) if sel_sub != "all" else False
        allowed_theory = [s for s in allowed_subjects if "lab" not in s.lower()]
        allowed_labs = [s for s in allowed_subjects if "lab" in s.lower()]

        students = q("select * from students where sem=%s and dept=%s and branch=%s order by roll", (sem, dept, branch))
        
        rows = []
        if sel_sub != "all":
            sids = [st["id"] for st in students]
            marks_by_sid, att_by_sid = {}, {}
            if sids:
                for m in q("select student_id, exam, score from marks where student_id = any(%s) and subject=%s", (sids, sel_sub)):
                    marks_by_sid.setdefault(m["student_id"], []).append(m)
                for a_row in q("select student_id, count(*) t, sum(present) a from attendance where student_id = any(%s) and subject=%s group by student_id", (sids, sel_sub)):
                    att_by_sid[a_row["student_id"]] = a_row

            can_edit = is_admin or is_adv or (sel_sub in allowed_subjects)
            for st in students:
                sid_val = st["id"]
                mks = marks_by_sid.get(sid_val, [])
                att = att_by_sid.get(sid_val)
                tot_cls = int(att["t"] if (att and att["t"]) else 1)
                att_cls = int(att["a"] if (att and att["a"] is not None) else 1)
                pct = round(att_cls * 100.0 / tot_cls, 1) if tot_cls else 100.0

                if sel_is_lab:
                    int_lab = None
                    ext_lab = None
                    for m in mks:
                        e = (m["exam"] or "").strip().lower()
                        if "int" in e and "lab" in e: int_lab = m["score"]
                        elif "ext" in e and "lab" in e: ext_lab = m["score"]
                    rows.append({
                        "student": st,
                        "is_lab": True,
                        "internal_lab_exam": int_lab,
                        "external_lab_exam": ext_lab,
                        "attended": att_cls,
                        "total_classes": tot_cls,
                        "att_pct": pct,
                        "can_edit": can_edit
                    })
                else:
                    ia1, ia2, asg = None, None, None
                    sem_exam = None
                    for m in mks:
                        e = (m["exam"] or "").strip().lower()
                        if "1" in e and "internal" in e: ia1 = m["score"]
                        elif "2" in e and "internal" in e: ia2 = m["score"]
                        elif "assign" in e or "asg" in e: asg = m["score"]
                        elif "sem" in e or "final" in e or "external" in e or "see" in e: sem_exam = m["score"]
                    sc = [x for x in (ia1, ia2, asg) if x is not None]
                    avg_sc = round(sum(sc) / len(sc), 1) if sc else None
                    tot_sc = sum(sc) if sc else None

                    rows.append({
                        "student": st,
                        "is_lab": False,
                        "ia1": ia1,
                        "ia2": ia2,
                        "assignment": asg,
                        "avg_score": avg_sc,
                        "total_score": tot_sc,
                        "attended": att_cls,
                        "total_classes": tot_cls,
                        "att_pct": pct,
                        "sem_exam": sem_exam if sem_exam is not None else "Not yet completed",
                        "sem_exam_note": "Held in January" if sem_exam is None else "",
                        "can_edit": can_edit
                    })

            att_list = [r["att_pct"] for r in rows if r["att_pct"] is not None]
            if sel_is_lab:
                sub_stats = {
                    "is_lab": True,
                    "avg_att": round(sum(att_list) / len(att_list), 1) if att_list else "-",
                    "int_lab_count": sum(1 for r in rows if r.get("internal_lab_exam") is not None),
                    "ext_lab_count": sum(1 for r in rows if r.get("external_lab_exam") is not None)
                }
            else:
                ia1_list = [r["ia1"] for r in rows if r["ia1"] is not None]
                ia2_list = [r["ia2"] for r in rows if r["ia2"] is not None]
                asg_list = [r["assignment"] for r in rows if r["assignment"] is not None]
                sub_stats = {
                    "is_lab": False,
                    "avg_ia1": round(sum(ia1_list) / len(ia1_list), 1) if ia1_list else "-",
                    "avg_ia2": round(sum(ia2_list) / len(ia2_list), 1) if ia2_list else "-",
                    "avg_asg": round(sum(asg_list) / len(asg_list), 1) if asg_list else "-",
                    "avg_att": round(sum(att_list) / len(att_list), 1) if att_list else "-"
                }
        else:
            sub_stats = {}
            all_acad = get_all_students_academics(q, students, sem, dept, branch)
            for st in students:
                rows.append({
                    "student": st,
                    "academics": all_acad.get(st["id"], [])
                })

        return render_template("academics.html",
                               is_parent=False,
                               sem=sem,
                               user_info=u,
                               is_admin=is_admin,
                               is_adv=is_adv,
                               my_subject=my_subject,
                               allowed_subjects=allowed_subjects,
                               allowed_theory=allowed_theory,
                               allowed_labs=allowed_labs,
                               all_subjects=sem_subs,
                               sel_sub=sel_sub,
                               sel_is_lab=sel_is_lab,
                               rows=rows,
                               sub_stats=sub_stats,
                               students=students)

    @app.route("/academics/save-marks", methods=["POST"])
    @need(*STAFF)
    def academics_save_marks():
        f = request.form
        student_id = f.get("student_id", type=int)
        subject = f.get("subject", "").strip()
        sem = f.get("sem", type=int) or cur_sem()
        dept, branch = cur_scope()
        
        st = q("select * from students where id=%s and dept=%s and branch=%s", (student_id, dept, branch), True)
        if not st:
            flash("Student not found.")
            return redirect(f"/academics?sem={sem}&subject={subject}")

        is_admin = session.get("role") == "admin"
        is_adv = can_adv(st["sem"])
        u = q("select * from users where id=%s", (session["uid"],), True)
        my_subject = (u["subject"] if u and "subject" in u.keys() and u["subject"] else "").strip()
        fac_tt_subs = [r["subject"] for r in q("select distinct subject from timetable where sem=%s and dept=%s and branch=%s and faculty=%s and subject not in ('Break', 'Lunch') and trim(subject) != ''", (st["sem"], dept, branch, session["name"]))]
        allowed = []
        if my_subject: allowed.append(my_subject)
        for s in fac_tt_subs:
            if s not in allowed: allowed.append(s)

        if not (is_admin or is_adv or (subject in allowed)):
            flash(f"Permission denied: You can only edit marks for your assigned subject ({', '.join(allowed)}).")
            return redirect(f"/academics?sem={sem}&subject={subject}")

        is_lab = "lab" in subject.lower()
        def parse_score(val, max_s=100 if is_lab else 25):
            val = val.strip()
            if not val: return None
            try:
                num = int(float(val))
                return max(0, min(max_s, num))
            except Exception:
                return None

        def upsert_mark(exam_name, val):
            run("delete from marks where student_id=%s and subject=%s and exam=%s", (student_id, subject, exam_name))
            run("insert into marks(student_id, subject, exam, score) values(%s,%s,%s,%s)", (student_id, subject, exam_name, val))

        saved = []
        if is_lab:
            if "internal_lab_exam" in f:
                v = parse_score(f["internal_lab_exam"], 100)
                if v is not None:
                    upsert_mark("Internal Lab Exam", v)
                    saved.append(f"Internal Lab Exam: {v}/100")
                elif f["internal_lab_exam"].strip() == "":
                    run("delete from marks where student_id=%s and subject=%s and exam='Internal Lab Exam'", (student_id, subject))

            if "external_lab_exam" in f:
                v = parse_score(f["external_lab_exam"], 100)
                if v is not None:
                    upsert_mark("External Lab Exam", v)
                    saved.append(f"External Lab Exam: {v}/100")
                elif f["external_lab_exam"].strip() == "":
                    run("delete from marks where student_id=%s and subject=%s and exam='External Lab Exam'", (student_id, subject))
        else:
            if "ia1" in f:
                v = parse_score(f["ia1"], 25)
                if v is not None:
                    upsert_mark("Internal 1", v)
                    saved.append(f"IA1: {v}/25")
                elif f["ia1"].strip() == "":
                    run("delete from marks where student_id=%s and subject=%s and exam='Internal 1'", (student_id, subject))

            if "ia2" in f:
                v = parse_score(f["ia2"], 25)
                if v is not None:
                    upsert_mark("Internal 2", v)
                    saved.append(f"IA2: {v}/25")
                elif f["ia2"].strip() == "":
                    run("delete from marks where student_id=%s and subject=%s and exam='Internal 2'", (student_id, subject))

            if "assignment" in f:
                v = parse_score(f["assignment"], 25)
                if v is not None:
                    upsert_mark("Assignment", v)
                    saved.append(f"Assignment: {v}/25")
                elif f["assignment"].strip() == "":
                    run("delete from marks where student_id=%s and subject=%s and exam='Assignment'", (student_id, subject))

        if saved:
            flash(f"Saved marks for {st['name']} ({subject}): {', '.join(saved)}.")
        else:
            flash(f"Updated marks for {st['name']} ({subject}).")

        return redirect(f"/academics?sem={sem}&subject={subject}")

    @app.route("/assignments", methods=["GET"])
    @need(*ALL)
    def assignments():
        P = session.get("role") in VIEWERS
        if P:
            sid_val = sid()
            s = q("select * from students where id=%s", (sid_val,), True)
            sem = s["sem"]
            subs = q("""
                select s.id, s.*, coalesce(a.description, '') as description, 
                       coalesce(a.due_date, s.due_date) as asg_due 
                from submissions s 
                left join assignments a on a.id = s.assignment_id 
                where s.student_id=%s 
                order by s.due_date desc, s.id desc
            """, (s["id"],))
            
            tot = len(subs)
            on_time = len([x for x in subs if x["status"] == "submitted" and (x["days_late"] or 0) <= 0])
            late_cnt = len([x for x in subs if (x["days_late"] or 0) > 0])
            pending_cnt = len([x for x in subs if x["status"] == "pending"])
            avg_late = round(sum(x["days_late"] or 0 for x in subs) / tot, 1) if tot > 0 else 0
            
            return render_template("assignments.html",
                                   is_parent=True,
                                   s=s,
                                   sem=sem,
                                   subs=subs,
                                   tot=tot,
                                   on_time=on_time,
                                   late_cnt=late_cnt,
                                   pending_cnt=pending_cnt,
                                   avg_late=avg_late)

        # Faculty / Class Advisor / Admin view
        sem = cur_sem(); dept, branch = cur_scope()
        u = q("select * from users where id=%s", (session["uid"],), True)
        is_admin = session.get("role") == "admin"
        is_adv = can_adv(sem)
        my_subject = (u["subject"] if u and "subject" in u.keys() and u["subject"] else "").strip()

        # Semester subjects
        sem_subs = [r["subject"] for r in q("select distinct subject from timetable where sem=%s and dept=%s and branch=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, dept, branch))]
        if not sem_subs:
            sem_subs = [r["subject"] for r in q("select distinct subject from marks where student_id in (select id from students where sem=%s and dept=%s and branch=%s) and trim(subject) != '' order by subject", (sem, dept, branch))]
        if not sem_subs and my_subject:
            sem_subs = [my_subject]

        # Allowed subjects
        if is_admin or is_adv:
            allowed_subjects = list(sem_subs)
        else:
            fac_tt_subs = [r["subject"] for r in q("select distinct subject from timetable where sem=%s and dept=%s and branch=%s and faculty=%s and subject not in ('Break', 'Lunch') and trim(subject) != '' order by subject", (sem, dept, branch, session["name"]))]
            allowed_subjects = []
            if my_subject: allowed_subjects.append(my_subject)
            for sub_name in fac_tt_subs:
                if sub_name not in allowed_subjects: allowed_subjects.append(sub_name)
            if not allowed_subjects:
                allowed_subjects = [my_subject] if my_subject else (sem_subs[:1] if sem_subs else ["General"])

        req_sub = request.args.get("subject", "all").strip()
        if req_sub != "all" and req_sub in allowed_subjects:
            sel_sub = req_sub
        else:
            sel_sub = "all" if (is_admin or is_adv) else (allowed_subjects[0] if allowed_subjects else "all")

        # Fetch declared assignments
        if sel_sub != "all":
            asgs = q("""
                select a.*, 
                       (select count(*) from submissions s where s.assignment_id=a.id and s.status='submitted') as submitted_count,
                       (select count(*) from students st where st.sem=a.sem and st.dept=a.dept and st.branch=a.branch) as total_students
                from assignments a 
                where a.sem=%s and a.dept=%s and a.branch=%s and a.subject=%s
                order by a.due_date desc, a.id desc
            """, (sem, dept, branch, sel_sub))
        else:
            asgs = q("""
                select a.*, 
                       (select count(*) from submissions s where s.assignment_id=a.id and s.status='submitted') as submitted_count,
                       (select count(*) from students st where st.sem=a.sem and st.dept=a.dept and st.branch=a.branch) as total_students
                from assignments a 
                where a.sem=%s and a.dept=%s and a.branch=%s
                order by a.due_date desc, a.id desc
            """, (sem, dept, branch))

        # Optional single assignment focus for grading / submission tracking
        selected_asg = None
        students_subs = []
        asg_id = request.args.get("asg_id")
        if asg_id:
            try:
                selected_asg = q("select * from assignments where id=%s and dept=%s and branch=%s", (int(asg_id), dept, branch), True)
            except Exception:
                selected_asg = None
        elif asgs:
            selected_asg = asgs[0]

        if selected_asg:
            students_subs = q("""
                select st.id as student_id, st.name, st.usn, st.roll,
                       s.id as sub_id, s.submitted_date, s.days_late, s.status, s.title
                from students st
                left join submissions s on s.student_id=st.id and s.assignment_id=%s
                where st.sem=%s and st.dept=%s and st.branch=%s
                order by st.roll, st.id
            """, (selected_asg["id"], sem, dept, branch))

        return render_template("assignments.html",
                               is_parent=False,
                               sem=sem,
                               allowed_subjects=allowed_subjects,
                               sem_subs=sem_subs,
                               sel_sub=sel_sub,
                               asgs=asgs,
                               selected_asg=selected_asg,
                               students_subs=students_subs,
                               is_admin=is_admin,
                               is_adv=is_adv)

    @app.route("/assignments/create", methods=["POST"])
    @need(*STAFF)
    def assignments_create():
        sem = int(request.form.get("sem") or cur_sem())
        dept, branch = cur_scope()
        subject = request.form.get("subject", "").strip()
        title = request.form.get("title", "").strip()
        due_date = request.form.get("due_date", "").strip()
        description = request.form.get("description", "").strip()

        if not subject or not title or not due_date:
            flash("Please provide subject, title, and last date.")
            return redirect(f"/assignments?sem={sem}")

        cur = db().execute("""
            insert into assignments(sem, subject, title, due_date, description, created_by, dept, branch)
            values(%s,%s,%s,%s,%s,%s,%s,%s) returning id
        """, (sem, subject, title, due_date, description, session["name"], dept, branch))
        asg_id = cur.fetchone()["id"]
        db().commit()

        # Automatically populate submissions for all students in this semester as pending
        students = q("select id from students where sem=%s and dept=%s and branch=%s", (sem, dept, branch))
        for st in students:
            db().execute("""
                insert into submissions(student_id, assignment_id, subject, title, due_date, submitted_date, days_late, status)
                values(%s,%s,%s,%s,%s,%s,%s,%s)
            """, (st["id"], asg_id, subject, title, due_date, "", 0, "pending"))
        db().commit()

        flash(f"Assignment declared! '{title}' for {subject} with last date {due_date} is now active.")
        return redirect(f"/assignments?sem={sem}&subject={subject}&asg_id={asg_id}")

    @app.route("/assignments/edit/<int:asg_id>", methods=["POST"])
    @need(*STAFF)
    def assignments_edit(asg_id):
        dept, branch = cur_scope()
        if not q("select 1 from assignments where id=%s and dept=%s and branch=%s", (asg_id, dept, branch), True):
            flash("Assignment not found."); return redirect("/assignments")
        title = request.form.get("title", "").strip()
        due_date = request.form.get("due_date", "").strip()
        description = request.form.get("description", "").strip()

        if not title or not due_date:
            flash("Title and last date cannot be empty.")
            return redirect(request.referrer or f"/assignments?asg_id={asg_id}")

        run("update assignments set title=%s, due_date=%s, description=%s where id=%s",
            (title, due_date, description, asg_id))
        run("update submissions set title=%s, due_date=%s where assignment_id=%s",
            (title, due_date, asg_id))

        # Recalculate days_late for submitted students
        try:
            due_dt = dt_mod.datetime.strptime(due_date, "%Y-%m-%d").date()
            subs = q("select id, submitted_date, status from submissions where assignment_id=%s", (asg_id,))
            for sb in subs:
                if sb["status"] == "submitted" and sb["submitted_date"]:
                    try:
                        sub_dt = dt_mod.datetime.strptime(sb["submitted_date"], "%Y-%m-%d").date()
                        d_late = max(0, (sub_dt - due_dt).days)
                        run("update submissions set days_late=%s where id=%s", (d_late, sb["id"]))
                    except Exception:
                        pass
        except Exception:
            pass

        flash("Assignment details and deadlines updated.")
        return redirect(request.referrer or f"/assignments?asg_id={asg_id}")

    @app.route("/assignments/delete/<int:asg_id>", methods=["POST"])
    @need(*STAFF)
    def assignments_delete(asg_id):
        dept, branch = cur_scope()
        asg = q("select sem, subject from assignments where id=%s and dept=%s and branch=%s", (asg_id, dept, branch), True)
        if not asg:
            flash("Assignment not found."); return redirect("/assignments")
        run("delete from submissions where assignment_id=%s", (asg_id,))
        run("delete from assignments where id=%s", (asg_id,))
        flash("Assignment and associated student submissions deleted.")
        return redirect(f"/assignments?sem={asg['sem'] if asg else 1}")

    @app.route("/assignments/save-single", methods=["POST"])
    @need(*STAFF)
    def assignments_save_single():
        dept, branch = cur_scope()
        asg_id = int(request.form.get("assignment_id"))
        student_id = int(request.form.get("student_id"))
        status = request.form.get("status", "submitted").strip()
        sub_date = request.form.get("submitted_date", "").strip()

        asg = q("select * from assignments where id=%s and dept=%s and branch=%s", (asg_id, dept, branch), True)
        if not asg:
            flash("Assignment not found.")
            return redirect("/assignments")

        days_late = 0
        if status == "submitted":
            if not sub_date:
                sub_date = dt_mod.date.today().strftime("%Y-%m-%d")
            try:
                due_dt = dt_mod.datetime.strptime(asg["due_date"], "%Y-%m-%d").date()
                sub_dt = dt_mod.datetime.strptime(sub_date, "%Y-%m-%d").date()
                days_late = max(0, (sub_dt - due_dt).days)
            except Exception:
                days_late = 0
        else:
            sub_date = ""
            try:
                due_dt = dt_mod.datetime.strptime(asg["due_date"], "%Y-%m-%d").date()
                today = dt_mod.date.today()
                days_late = max(0, (today - due_dt).days) if today > due_dt else 0
            except Exception:
                days_late = 0

        existing = q("select id from submissions where assignment_id=%s and student_id=%s", (asg_id, student_id), True)
        if existing:
            run("update submissions set status=%s, submitted_date=%s, days_late=%s where id=%s",
                (status, sub_date, days_late, existing["id"]))
        else:
            run("""
                insert into submissions(student_id, assignment_id, subject, title, due_date, submitted_date, days_late, status)
                values(%s,%s,%s,%s,%s,%s,%s,%s)
            """, (student_id, asg_id, asg["subject"], asg["title"], asg["due_date"], sub_date, days_late, status))

        st = q("select name from students where id=%s", (student_id,), True)
        st_name = st["name"] if st else "Student"
        flash(f"Updated submission for {st_name}: {status.capitalize()} ({days_late} day(s) late).")
        return redirect(request.referrer or f"/assignments?asg_id={asg_id}")

    @app.route("/assignments/bulk-mark-ontime/<int:asg_id>", methods=["POST"])
    @need(*STAFF)
    def assignments_bulk_ontime(asg_id):
        dept, branch = cur_scope()
        asg = q("select * from assignments where id=%s and dept=%s and branch=%s", (asg_id, dept, branch), True)
        if not asg:
            flash("Assignment not found.")
            return redirect("/assignments")

        run("""
            update submissions 
            set status='submitted', submitted_date=%s, days_late=0 
            where assignment_id=%s and (status != 'submitted' or status is null or days_late > 0)
        """, (asg["due_date"], asg_id))

        flash(f"All students for '{asg['title']}' marked as On Time (0 days late)!")
        return redirect(request.referrer or f"/assignments?asg_id={asg_id}")

    @app.route("/api/assignments/record", methods=["POST"])
    @need(*STAFF)
    def api_assignments_record():
        data = request.get_json(force=True) or {}
        asg_id = int(data.get("assignment_id", 0))
        student_id = int(data.get("student_id", 0))
        status = data.get("status", "submitted")
        sub_date = (data.get("submitted_date") or "").strip()

        dept, branch = cur_scope()
        asg = q("select * from assignments where id=%s and dept=%s and branch=%s", (asg_id, dept, branch), True)
        if not asg:
            return jsonify(error="Assignment not found"), 404

        days_late = 0
        if status == "submitted":
            if not sub_date:
                sub_date = dt_mod.date.today().strftime("%Y-%m-%d")
            try:
                due_dt = dt_mod.datetime.strptime(asg["due_date"], "%Y-%m-%d").date()
                sub_dt = dt_mod.datetime.strptime(sub_date, "%Y-%m-%d").date()
                days_late = max(0, (sub_dt - due_dt).days)
            except Exception:
                days_late = 0
        else:
            sub_date = ""
            try:
                due_dt = dt_mod.datetime.strptime(asg["due_date"], "%Y-%m-%d").date()
                today = dt_mod.date.today()
                days_late = max(0, (today - due_dt).days) if today > due_dt else 0
            except Exception:
                days_late = 0

        existing = q("select id from submissions where assignment_id=%s and student_id=%s", (asg_id, student_id), True)
        if existing:
            run("update submissions set status=%s, submitted_date=%s, days_late=%s where id=%s",
                (status, sub_date, days_late, existing["id"]))
        else:
            run("""
                insert into submissions(student_id, assignment_id, subject, title, due_date, submitted_date, days_late, status)
                values(%s,%s,%s,%s,%s,%s,%s,%s)
            """, (student_id, asg_id, asg["subject"], asg["title"], asg["due_date"], sub_date, days_late, status))

        st = q("select * from students where id=%s", (student_id,), True)
        a = analyse(st) if st else {}

        return jsonify(
            success=True,
            status=status,
            submitted_date=sub_date,
            days_late=days_late,
            new_pred=a.get("pred", 0),
            new_late=a.get("late", 0)
        )
