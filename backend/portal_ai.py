_tts_session = None
_tts_cache = {}
import datetime as dt
from flask import request, session, render_template, jsonify, redirect
import ml, ai_summary, ai2
from ai2 import CHAT
from extra import get_student_academics

def register(app, q, run, analyse, need, THRESH, cur_sem, cur_scope):
    one = lambda sql, a=(): q(sql, a, True)
    def ctx():
        u = one("select * from users where id=%s", (session["uid"],)); s = one("select * from students where id=%s", (u["student_id"],))
        subj = [[r["subject"], round(float(r["v"]))] for r in q("select subject, avg(score) v from marks where student_id=%s group by subject", (s["id"],))]
        return u, s, analyse(s), subj, (min(subj, key=lambda x: x[1])[0] if subj else "-")

    def _personal_dashboard(is_student=False):
        u, s, a, subj, weak = ctx(); i = (s["id"],)
        d_scope = s["dept"] if "dept" in s.keys() and s["dept"] else "CSE"
        b_scope = s["branch"] if "branch" in s.keys() and s["branch"] is not None else ""
        st_peers = q("select id from students where sem=%s and dept=%s and branch=%s", (s["sem"], d_scope, b_scope))
        amap = analyse.batch(st_peers)
        allp = sorted([amap[x["id"]]["pred"] for x in st_peers], reverse=True)
        d = dt.date.today().strftime("%a"); d = d if d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat") else "Mon"
        acad_data = get_student_academics(q, s["id"], s["sem"])
        theory_courses = [c for c in acad_data if not c.get("is_lab")]
        lab_courses = [c for c in acad_data if c.get("is_lab")]
        
        # Fetch today's classes sorted chronologically by time
        today_classes = q("""
            select * from timetable 
            where day=%s and sem=%s and dept=%s and branch=%s
            order by case when length(time) = 4 and substr(time, 2, 1) = ':' then '0' || time else time end
        """, (d, s["sem"], d_scope, b_scope))
        def _parse_time(c):
            t_str = c["time"] if isinstance(c, dict) and "time" in c.keys() else (c if isinstance(c, str) else "")
            if not t_str: return (99, 99)
            try:
                parts = str(t_str).strip().split(":")
                return (int(parts[0]), int(parts[1]) if len(parts) > 1 else 0)
            except Exception:
                return (99, 99)
        today_classes = sorted(today_classes, key=_parse_time)

        # Child's subject-wise attendance for today
        today_iso = dt.date.today().isoformat()
        att_rows = q("""
            select a.subject, a.present, a.marked_by, a.date
            from attendance a
            where a.student_id=%s and (a.date=%s or a.date=current_date::text or a.date=(current_timestamp at time zone 'Asia/Kolkata')::date::text)
            order by a.id
        """, (s["id"], today_iso))

        from extra import SUBJECT_PALETTE, FALLBACK_PALETTE

        # Lookup today's scheduled times and faculties
        tt_sub_lookup = {}
        for cls in today_classes:
            s_name = (cls["subject"] or "").strip()
            if s_name and s_name.lower() not in tt_sub_lookup:
                tt_sub_lookup[s_name.lower()] = {
                    "time": cls["time"] if "time" in cls.keys() else "",
                    "faculty": cls["faculty"] if "faculty" in cls.keys() else ""
                }

        marked_att = []
        marked_subs = set()
        p_count = 0
        a_count = 0

        for r in att_rows:
            sub_name = (r["subject"] or "General").strip()
            marked_subs.add(sub_name.lower())
            is_present = bool(r["present"])
            if is_present: p_count += 1
            else: a_count += 1
            
            col = SUBJECT_PALETTE.get(sub_name, None)
            if not col:
                for k, c in SUBJECT_PALETTE.items():
                    if k.lower() == sub_name.lower(): col = c; break
            if not col:
                col = FALLBACK_PALETTE[sum(ord(ch) for ch in sub_name) % len(FALLBACK_PALETTE)]

            cls_info = tt_sub_lookup.get(sub_name.lower(), {})
            sched_time = cls_info.get("time", "")
            fac_display = r["marked_by"] or cls_info.get("faculty") or "Faculty"

            marked_att.append({
                "subject": sub_name,
                "present": is_present,
                "marked_by": fac_display,
                "time": sched_time,
                "color": col,
                "is_marked": True
            })

        # Sort marked attendance chronologically by class schedule time
        marked_att = sorted(marked_att, key=lambda x: _parse_time(x.get("time", "")))

        # Also identify any scheduled class for today not yet marked
        pending_classes = []
        for cls in today_classes:
            c_sub = cls["subject"]
            if c_sub in ("Break", "Lunch"): continue
            if c_sub.lower() not in marked_subs and not any(p["subject"].lower() == c_sub.lower() for p in pending_classes):
                col = SUBJECT_PALETTE.get(c_sub, None)
                if not col:
                    for k, c in SUBJECT_PALETTE.items():
                        if k.lower() == c_sub.lower(): col = c; break
                if not col:
                    col = FALLBACK_PALETTE[sum(ord(ch) for ch in c_sub) % len(FALLBACK_PALETTE)]
                pending_classes.append({
                    "subject": c_sub,
                    "time": cls["time"],
                    "faculty": cls["faculty"] or "Faculty",
                    "color": col,
                    "is_marked": False
                })

        child_today_att = {
            "marked": marked_att,
            "pending": pending_classes,
            "present_count": p_count,
            "absent_count": a_count,
            "total_marked": len(marked_att),
            "att_pct": round(p_count * 100.0 / len(marked_att), 1) if marked_att else None,
            "has_data": bool(marked_att or pending_classes)
        }

        active_lang = session.get("lang") or (u["lang"] if u and "lang" in u.keys() and u["lang"] else "English")

        return render_template("parent.html", s=s, a=a, u=u, lang=active_lang, text=ai_summary.summary(s["name"], a, active_lang), subj=subj, weak=weak,
            is_student=is_student,
            academics=acad_data,
            theory_courses=theory_courses,
            lab_courses=lab_courses,
            child_today_att=child_today_att,
            att=[[r["w"], round(float(r["v"]))] for r in q("select case when date ~ '^\\d{4}-\\d{2}-\\d{2}' then to_char(date::date, 'WW') else '00' end as w, avg(present)*100 as v from attendance where student_id=%s group by w order by w", i)],
            rank=allp.index(a["pred"]) + 1, total=len(allp), today=d, thresh=THRESH, tatt=ai2.today_att(q, s["sem"], d_scope, b_scope), ins=ai2.insights(q, s, a, subj, THRESH, active_lang),
            heat=[r["present"] for r in q("select present from (select present, date from attendance where student_id=%s order by date desc limit 42) sub order by date", i)],
            classes=today_classes, marks=q("select * from marks where student_id=%s", i),
            subs=q("select * from submissions where student_id=%s order by case when due_date != '' then due_date else '9999' end asc, id asc", i),
            news=q("select * from announcements where sem=%s and dept=%s and branch=%s and id not in (select notif_id from dismissed_notifications where user_id=%s and notif_type='news') order by id desc limit 4", (s["sem"], d_scope, b_scope, u["id"])),
            notes=q("select * from alerts where student_id=%s and channel != 'portal' and id not in (select notif_id from dismissed_notifications where user_id=%s and notif_type='alert') order by id desc limit 5", (s["id"], u["id"])),
            portal_notes=q("select * from alerts where student_id=%s and channel='portal' and id not in (select notif_id from dismissed_notifications where user_id=%s and notif_type='alert') order by id desc limit 5", (s["id"], u["id"])),
            leaves=q("select * from leaves where student_id=%s and id not in (select notif_id from dismissed_notifications where user_id=%s and notif_type='leave') order by id desc limit 3", (s["id"], u["id"])))

    @app.route("/parent")
    @need("parent")
    def parent():
        return _personal_dashboard(is_student=False)

    @app.route("/student")
    @need("student")
    def student_portal():
        return _personal_dashboard(is_student=True)

    @app.route("/notifications/clear", methods=["POST"])
    @need("parent", "student")
    def clear_notifications():
        u, s, a, subj, weak = ctx()
        d_scope = s["dept"] if "dept" in s.keys() and s["dept"] else "CSE"
        b_scope = s["branch"] if "branch" in s.keys() and s["branch"] is not None else ""
        for a_row in q("select id from alerts where student_id=%s", (s["id"],)):
            run("insert into dismissed_notifications(user_id, notif_type, notif_id) values(%s,%s,%s)", (u["id"], "alert", a_row["id"]))
        for l_row in q("select id from leaves where student_id=%s", (s["id"],)):
            run("insert into dismissed_notifications(user_id, notif_type, notif_id) values(%s,%s,%s)", (u["id"], "leave", l_row["id"]))
        for n_row in q("select id from announcements where sem=%s and dept=%s and branch=%s", (s["sem"], d_scope, b_scope)):
            run("insert into dismissed_notifications(user_id, notif_type, notif_id) values(%s,%s,%s)", (u["id"], "news", n_row["id"]))
        run("delete from alerts where student_id=%s", (s["id"],))
        from flask import flash
        flash("All notifications cleared.")
        return redirect("/student" if session.get("role") == "student" else "/parent")

    @app.route("/notifications/dismiss", methods=["POST"])
    @need("parent", "student")
    def dismiss_notification():
        u, s, a, subj, weak = ctx()
        ntype = request.form.get("type", "").strip()
        nid = request.form.get("id", type=int)
        if ntype and nid:
            run("insert into dismissed_notifications(user_id, notif_type, notif_id) values(%s,%s,%s)", (u["id"], ntype, nid))
            if ntype == "alert":
                run("delete from alerts where id=%s and student_id=%s", (nid, s["id"]))
        return redirect("/student" if session.get("role") == "student" else "/parent")

    @app.route("/api/plan")
    @need("parent", "student")
    def plan():
        u, s, a, subj, weak = ctx()
        active_lang = session.get("lang") or (u["lang"] if u and "lang" in u.keys() and u["lang"] else "English")
        fb = "\n".join([f"Give extra revision time to {weak} every day.", f"Attend every class and keep attendance above {THRESH}%.",
                        "Submit assignments before the due date.", "Solve one previous paper each weekend.", "Meet the faculty if any topic is unclear."])
        p = (f"Write a 5-line weekly study plan in {active_lang} for a student. Weakest subject: {weak}. Attendance {a['att']}%, average score {a['avg']}/25, "
             f"assignments {a['late']} days late on average. One short actionable line each, no numbering, no extra text.")
        return jsonify(lines=[l.strip("-•* 0123456789.") for l in ai_summary.gemini(p, fb).split("\n") if l.strip()][:6])

    @app.route("/api/predict")
    @need("parent", "student", "admin", "faculty")
    def predict():
        at, av, la = (float(request.args[k]) for k in ("att", "avg", "late"))
        p = float(ml.predict(at, av, la)); return jsonify(pred=p, risk=p < 40 or at < THRESH)

    @app.route("/assistant", methods=["GET", "POST"])
    @need("parent", "student")
    def assistant():
        u, s, a, subj, weak = ctx(); h = [(r["role"], r["text"]) for r in q("select role, text from chat where user_id=%s order by id desc limit 12", (u["id"],))][::-1]
        active_lang = session.get("lang") or (u["lang"] if u and "lang" in u.keys() and u["lang"] else "English")
        if request.method == "POST" and request.form.get("q", "").strip():
            qn = request.form["q"].strip()
            active_lang = session.get("lang") or (u["lang"] if u and "lang" in u.keys() and u["lang"] else "English")
            resolved_lang = ai2.detect_lang(qn, active_lang)
            is_day_att, date_type, date_val, disp_label = ai2.parse_attendance_query(qn)
            target_recs = ai2.fetch_day_attendance(q, s["id"], date_type or "today", date_val)
            today_recs = target_recs if (date_type == "today" or date_type is None) else ai2.fetch_day_attendance(q, s["id"], "today")

            if is_day_att:
                ans = ai2.format_day_attendance(s, a, resolved_lang, target_recs, date_type, date_val)
            else:
                att_status_desc = (
                    f"{len(today_recs)} classes recorded today: {[dict(r) for r in today_recs]}"
                    if today_recs else "NO_ATTENDANCE_RECORDED_FOR_TODAY_YET"
                )
                fb = ai2.fallback(qn, s, a, subj, THRESH, resolved_lang, today_recs=today_recs, day_recs=target_recs, date_type=date_type, date_val=date_val)
                audience = f"student {s['name']}" if session.get("role") == "student" else f"the parent of {s['name']}"
                p = (
                    f"You are a friendly academic coach speaking to {audience}. Reply strictly in {resolved_lang}, under 80 words. "
                    f"Overall attendance {a['att']}%, average score {a['avg']}/25, predicted final score {a['pred']}, subject averages {subj}, assignments {a['late']} days late on average. "
                    f"TODAY'S OFFICIAL ATTENDANCE: {att_status_desc}. "
                    f"CRITICAL RULE: Never state or imply the student was present or attended today if attendance has not been recorded yet. "
                    f"Question: {qn}"
                )
                ans = ai_summary.gemini(p, fb)
                if not today_recs:
                    ans_lower = ans.lower()
                    hallucination_triggers = [
                        "attended today", "attended class today", "attended classes today", "was present today", "is present today",
                        "attended the class today", "attended her class today", "attended his class today",
                        "उपस्थित रहे हैं", "उपस्थित थे", "उपस्थित थी", "उपस्थित है", "हाजिर थे",
                        "ಹಾಜರಾಗಿದ್ದಾರೆ", "ಹಾಜರಾಗಿದ್ದಾಳೆ", "ಹಾಜರಾಗಿದ್ದಾನೆ", "ಬಂದಿದ್ದಾರೆ"
                    ]
                    if any(trig in ans_lower or trig in ans for trig in hallucination_triggers):
                        ans = fb
            run("insert into chat(user_id, role, text) values(%s,%s,%s)", (u["id"], "me", qn))
            run("insert into chat(user_id, role, text) values(%s,%s,%s)", (u["id"], "ai", ans))
            return redirect("/assistant")
        return render_template("assistant.html", chat=h, weak=weak, lang=active_lang)

    @app.route("/staff")
    @need("admin", "faculty")
    def staff():
        sem = cur_sem(); d, b = cur_scope()
        st = q("select * from students where sem=%s and dept=%s and branch=%s", (sem, d, b))
        amap = analyse.batch(st)
        rows = [(s, amap[s["id"]]) for s in st]
        return render_template("staff.html", rows=rows, students=st, worst=sorted(rows, key=lambda r: r[1]["pred"])[:4],
            best=sorted(rows, key=lambda r: -r[1]["pred"])[:4], imp=[float(x) for x in ml.importance()], tatt=ai2.today_att(q, sem, d, b), drops=ai2.drops(q, sem, d, b),
            pend=one("select count(*) c from leaves l join students s on s.id=l.student_id where l.status='Pending' and s.sem=%s and s.dept=%s and s.branch=%s", (sem, d, b))["c"],
            log=q("select a.*, s.name from alerts a join students s on s.id=a.student_id where s.sem=%s and s.dept=%s and s.branch=%s order by a.id desc limit 6", (sem, d, b)),
            msgs=q("select m.*, s.name from messages m join students s on s.id=m.student_id where (%s='admin' or m.faculty_id=%s) and s.sem=%s and s.dept=%s and s.branch=%s order by m.id desc limit 4", (session["role"], session["uid"], sem, d, b)))

    @app.route("/api/insight")
    @need("admin", "faculty")
    def insight():
        d, b = cur_scope()
        st_list = q("select id, name from students where sem=%s and dept=%s and branch=%s", (cur_sem(), d, b))
        amap = analyse.batch(st_list)
        r = [(s["name"], amap[s["id"]]) for s in st_list if amap[s["id"]]["risk"]]
        fb = (f"{len(r)} student(s) are at risk: " + ", ".join(n for n, _ in r) + ". Hold a short counselling session with them this week and alert their parents.") if r else "No student is at risk right now."
        p = ("You advise college faculty. In 3 short sentences, summarise this class and recommend actions. At-risk students: "
             + "; ".join(f"{n} (attendance {a['att']}%, avg {a['avg']}, predicted {a['pred']})" for n, a in r))
        return jsonify(text=ai_summary.gemini(p, fb))

    @app.route("/api/tts")
    def api_tts():
        global _tts_session
        import re, requests
        text = request.args.get("text", "").strip()
        lang = request.args.get("lang", "").strip().lower()
        if not text:
            return "", 400
        if re.search(r'[\u0C80-\u0CFF]', text) or lang in ("kannada", "kn", "kn-in"):
            tl = "kn"
        elif re.search(r'[\u0C00-\u0C7F]', text) or lang in ("telugu", "te", "te-in"):
            tl = "te"
        elif re.search(r'[\u0B80-\u0BFF]', text) or lang in ("tamil", "ta", "ta-in"):
            tl = "ta"
        elif re.search(r'[\u0D00-\u0D7F]', text) or lang in ("malayalam", "ml", "ml-in"):
            tl = "ml"
        elif re.search(r'[\u0980-\u09FF]', text) or lang in ("bengali", "bn", "bn-in"):
            tl = "bn"
        elif re.search(r'[\u0A80-\u0AFF]', text) or lang in ("gujarati", "gu", "gu-in"):
            tl = "gu"
        elif lang in ("marathi", "mr", "mr-in"):
            tl = "mr"
        elif re.search(r'[\u0900-\u097F]', text) or lang in ("hindi", "hi", "hi-in"):
            tl = "hi"
        else:
            tl = "en-IN"

        # Clean text of markdown, emojis and non-verbal symbols
        clean_text = re.sub(r'[*#_~`>•\n✅❌🚨⚠️🔊⏹️⏳]+', ' ', text).strip()
        clean_text = re.sub(r'\s+', ' ', clean_text)[:500]
        cache_key = (tl, clean_text)
        if cache_key in _tts_cache:
            from flask import Response
            resp = Response(_tts_cache[cache_key], mimetype="audio/mpeg")
            resp.headers["Cache-Control"] = "public, max-age=86400"
            return resp

        # Split into readable sentence chunks
        raw_parts = re.split(r'([.?!।\n,]+)', clean_text)
        chunks = []
        curr = ""
        for p in raw_parts:
            if len(curr) + len(p) < 130:
                curr += p
            else:
                if curr.strip(): chunks.append(curr.strip())
                curr = p
        if curr.strip():
            chunks.append(curr.strip())
        if not chunks:
            chunks = [clean_text[:130]]

        if _tts_session is None:
            _tts_session = requests.Session()
            _tts_session.headers.update({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            })

        audio_frames = []
        # Process up to 3 chunks (~350 chars) for fast response
        for chunk in chunks[:3]:
            if not chunk.strip(): continue
            try:
                params = {"ie": "UTF-8", "q": chunk.strip(), "tl": tl, "client": "tw-ob"}
                r = _tts_session.get("https://translate.google.com/translate_tts", params=params, timeout=7.0)
                if r.status_code == 200 and len(r.content) > 300:
                    audio_frames.append(r.content)
            except Exception as ce:
                print(f"[TTS Chunk Warn]: {ce}")
                if audio_frames:
                    break

        if audio_frames:
            combined = b"".join(audio_frames)
            if len(_tts_cache) < 200:
                _tts_cache[cache_key] = combined
            from flask import Response
            resp = Response(combined, mimetype="audio/mpeg")
            resp.headers["Cache-Control"] = "public, max-age=86400"
            return resp

        return "", 500

    @app.route("/api/transcribe", methods=["POST"])
    def api_transcribe():
        import os, requests
        audio_file = request.files.get("audio") or request.files.get("file")
        if not audio_file:
            return jsonify(error="No audio file provided", text=""), 400

        lang = request.form.get("lang", "").strip().lower()
        lang_map = {
            "kannada": "kn", "kn": "kn", "kn-in": "kn",
            "hindi": "hi", "hi": "hi", "hi-in": "hi",
            "telugu": "te", "te": "te", "te-in": "te",
            "tamil": "ta", "ta": "ta", "ta-in": "ta",
            "malayalam": "ml", "ml": "ml", "ml-in": "ml",
            "marathi": "mr", "mr": "mr", "mr-in": "mr",
            "bengali": "bn", "bn": "bn", "bn-in": "bn",
            "gujarati": "gu", "gu": "gu", "gu-in": "gu",
            "english": "en", "en": "en", "en-in": "en", "en-us": "en"
        }
        whisper_lang = lang_map.get(lang)

        groq_key = os.getenv("GROQ_API_KEY")
        if not groq_key:
            return jsonify(error="GROQ_API_KEY not configured", text=""), 500

        try:
            filename = audio_file.filename or "recording.webm"
            content_type = audio_file.content_type or "audio/webm"
            audio_bytes = audio_file.read()
            if not audio_bytes or len(audio_bytes) < 100:
                return jsonify(error="Audio recording too short", text=""), 400

            files = {"file": (filename, audio_bytes, content_type)}
            data = {"model": "whisper-large-v3-turbo", "response_format": "json"}
            if whisper_lang:
                data["language"] = whisper_lang

            headers = {"Authorization": "Bearer " + groq_key.strip()}
            r = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers=headers,
                files=files,
                data=data,
                timeout=15.0
            )
            if r.status_code == 200:
                res = r.json()
                text = res.get("text", "").strip()
                return jsonify(text=text, success=True)
            else:
                print(f"[Transcribe Error] Groq API returned {r.status_code}: {r.text}")
                return jsonify(error=f"Transcription service returned {r.status_code}", text=""), 502
        except Exception as e:
            print("[Transcribe Exception]:", e)
            return jsonify(error=str(e), text=""), 500
