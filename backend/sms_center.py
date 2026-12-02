"""SMS & WhatsApp center for class advisors, faculty and admin: preview, send, test, phone editing, delivery log, resend."""
import os
from flask import request, redirect, render_template, flash, session
import alerts, config, pgdb
try: import ai_summary
except ImportError: ai_summary = None

def register(app, db, q, run, analyse, need, advisor, adv_ok, cur_sem, THRESH, cur_scope):
    if config.DATABASE_URL:
        try:
            c = pgdb.connect()
            pgdb.ensure_schema(c)
            count = c.execute("select count(*) as cnt from sms_log").fetchone()["cnt"]
            if count == 0:
                c.execute("""
                    insert into sms_log(student_id, parent_id, phone, channel, message, status, provider, ref, error, sent_by, created_at)
                    select a.student_id, u.id, coalesce(u.phone, ''), a.channel, a.message, a.status, 'simulate', '', '', 'Faculty', coalesce(a.date, current_timestamp)
                    from alerts a
                    left join users u on u.student_id = a.student_id and u.role = 'parent'
                """)
            c.commit()
            c.close()
        except Exception as e:
            print("[SMS_CENTER] DB seed note:", e)

    COOLDOWN = int(os.getenv("ALERT_COOLDOWN_HOURS", "0"))
    STAFF = ("admin", "faculty")

    def msg(s, a):
        return f"Early-intervention alert: {s['name']} is at risk. Attendance {a['att']}%, predicted final score {a['pred']}/100. Please contact the class advisor. - {os.getenv('COLLEGE_NAME', 'College')}"

    def local(text, lang):
        if lang in (None, "", "English") or not ai_summary:
            return text
        return ai_summary.gemini(f"Translate this SMS into {lang}. Keep names and numbers unchanged. Output only the translation: {text}", text)

    def parents(sid):
        return q("select id, name, phone, lang from users where role='parent' and student_id=%s", (int(sid),))

    def log_alert(sid, pid, phone, ch, text, r):
        sent_by = session.get("name") or "Staff"
        run("insert into sms_log(student_id,parent_id,phone,channel,message,status,provider,ref,error,sent_by) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (int(sid), pid, phone, ch, text, r["status"], r["provider"], r["ref"], r["error"], sent_by))
        # Keep alerts table in sync
        run("insert into alerts(student_id,channel,message,status) values(%s,%s,%s,%s)",
            (int(sid), ch, text, r["status"]))

    def mine(sid):
        d, b = cur_scope()
        return q("select * from students where id=%s and sem=%s and dept=%s and branch=%s", (int(sid), cur_sem(), d, b), True)

    @app.route("/sms")
    @need(*STAFF)
    def sms():
        rows = []
        sem = cur_sem()
        d, b = cur_scope()
        st_list = q("select * from students where sem=%s and dept=%s and branch=%s", (sem, d, b))
        sids = [s["id"] for s in st_list]
        amap = analyse.batch(st_list)
        last_map, par_map = {}, {}
        if sids:
            for r in q("""
                select distinct on (student_id) student_id, created_at
                from sms_log
                where student_id = any(%s) and status in ('sent','simulated')
                order by student_id, id desc
            """, (sids,)):
                last_map[r["student_id"]] = r["created_at"]
            for p in q("select * from users where student_id = any(%s) and role='parent' order by id", (sids,)):
                par_map.setdefault(p["student_id"], []).append(p)
        for s in st_list:
            a = amap[s["id"]]
            rows.append(dict(
                s=s,
                a=a,
                text=msg(s, a),
                last=last_map.get(s["id"]),
                ps=[dict(p=p, ok=bool(alerts.norm(p["phone"]))) for p in par_map.get(s["id"], [])]
            ))
        log_ = q("""
            select l.*, s.name sname
            from sms_log l
            join students s on s.id=l.student_id
            where s.sem=%s and s.dept=%s and s.branch=%s
            order by l.id desc limit 50
        """, (sem, d, b))
        return render_template(
            "sms_center.html",
            rows=rows,
            log=log_,
            mode=alerts.provider("sms"),
            wmode=alerts.provider("whatsapp"),
            cd=COOLDOWN,
            can_send=adv_ok()
        )

    @app.route("/sms/send", methods=["POST"])
    @need(*STAFF)
    @advisor
    def sms_send():
        ch, ok, bad, skip = request.form.get("channel", "sms"), 0, 0, 0
        sids = request.form.getlist("sid")
        if not sids:
            flash("No students were selected.")
            return redirect("/sms")

        for sid in sids:
            s = mine(sid)
            if not s:
                continue
            if COOLDOWN > 0 and not request.form.get("force"):
                if q("select 1 from sms_log where student_id=%s and channel=%s and status in ('sent','simulated') and created_at > current_timestamp - make_interval(hours => %s)", (int(sid), ch, COOLDOWN), True):
                    skip += 1
                    continue
            a = analyse(s)
            text = request.form.get("text_" + str(sid)) or msg(s, a)
            ps = parents(sid)
            if not ps:
                # Still log if student has no parent account registered
                r = dict(status="failed", provider="-", ref="", error="No parent login registered for student")
                log_alert(sid, None, "", ch, text, r)
                bad += 1
                continue

            for p in ps:
                body = local(text, p["lang"]) if request.form.get("translate") else text
                r = alerts.deliver(p["phone"], body, ch, [s["name"], str(a["att"]), str(a["pred"])])
                log_alert(sid, p["id"], p["phone"], ch, body, r)
                if r["status"] == "failed":
                    bad += 1
                else:
                    ok += 1

        prov_name = "WhatsApp Web / wa.me" if alerts.provider(ch) == "wa.me" else alerts.provider(ch)
        mode_str = "Simulated mode: logged in table & log; set keys in backend/.env for live cellular delivery" if alerts.provider(ch) == "simulate" else f"Live via {prov_name}"
        if skip > 0 and ok == 0:
            flash(f"Notice: {skip} alert(s) were skipped because an alert was already sent within the cooldown period ({COOLDOWN}h). Check 'Allow sending even if alerted recently' or click 'Resend' in the log to send anyway.")
        else:
            msg_parts = [f"Success: {ok} {ch.upper()} alert(s) processed ({mode_str})"]
            if bad: msg_parts.append(f"{bad} failed")
            if skip: msg_parts.append(f"{skip} skipped due to cooldown")
            flash(" · ".join(msg_parts) + ".")

        if ch == "whatsapp" and len(sids) == 1 and ok > 0:
            ps_first = parents(sids[0])
            if ps_first and ps_first[0].get("phone"):
                import urllib.parse
                to = alerts.norm(ps_first[0]["phone"]).lstrip("+")
                s_rec = mine(sids[0])
                text_to_send = request.form.get("text_" + str(sids[0])) or msg(s_rec, analyse(s_rec))
                return redirect(f"https://wa.me/{to}?text={urllib.parse.quote(text_to_send)}")

        return redirect("/sms")

    @app.route("/sms/test", methods=["POST"])
    @need(*STAFF)
    @advisor
    def sms_test():
        ch = request.form.get("channel", "sms")
        phone = request.form.get("phone", "").strip()
        r = alerts.deliver(phone, "Test message from the Early Intervention System. Your alerts are working.", ch)
        flash(f"Test {ch.upper()}: {r['status']}" + (f" ({r['error']})" if r["error"] else "") + f" via {r['provider']}.")
        return redirect("/sms")

    @app.route("/sms/phone/<int:uid>", methods=["POST"])
    @need(*STAFF)
    @advisor
    def sms_phone(uid):
        u = q("select student_id from users where id=%s and role='parent'", (uid,), True)
        if u and mine(u["student_id"]):
            run("update users set phone=%s where id=%s", (request.form["phone"].strip(), uid))
            flash("Parent phone number saved.")
        return redirect("/sms")

    @app.route("/sms/resend/<int:i>", methods=["POST"])
    @need(*STAFF)
    @advisor
    def sms_resend(i):
        l = q("select * from sms_log where id=%s", (i,), True)
        if l and mine(l["student_id"]):
            r = alerts.deliver(l["phone"], l["message"], l["channel"])
            log_alert(l["student_id"], l["parent_id"], l["phone"], l["channel"], l["message"], r)
            flash(f"Resend {l['channel'].upper()}: {r['status']}" + (f" ({r['error']})" if r["error"] else ""))
        return redirect("/sms")

    @app.route("/sms/clear-log", methods=["POST"])
    @need(*STAFF)
    @advisor
    def sms_clear_log():
        sem = cur_sem()
        d, b = cur_scope()
        run("""delete from sms_log where student_id in (select id from students where sem=%s and dept=%s and branch=%s)""", (sem, d, b))
        flash("All delivery logs for this semester have been cleared.")
        return redirect("/sms")

    @app.route("/sms/wa/<int:sid>/<int:pid>")
    @need(*STAFF)
    @advisor
    def sms_wa(sid, pid):
        import urllib.parse
        s = mine(sid)
        if not s: return redirect("/sms")
        p = q("select id, phone, lang from users where id=%s and role='parent' and student_id=%s", (pid, sid), True)
        if not p or not p["phone"]:
            flash("No valid phone number for this parent.")
            return redirect("/sms")
        a = analyse(s)
        text = msg(s, a)
        r = alerts.deliver(p["phone"], text, "whatsapp")
        log_alert(sid, pid, p["phone"], "whatsapp", text, r)
        to = alerts.norm(p["phone"]).lstrip("+")
        wa_url = f"https://wa.me/{to}?text={urllib.parse.quote(text)}"
        return redirect(wa_url)
