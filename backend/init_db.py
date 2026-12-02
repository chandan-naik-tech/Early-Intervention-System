import random
from werkzeug.security import generate_password_hash as h
import config, pgdb

random.seed(3)
c = pgdb.connect()
for t in "users students attendance marks submissions assignments announcements alerts timetable messages leaves chat settings dismissed_notifications sms_log".split():
    c.execute(f"drop table if exists {t} cascade")
c.commit()
pgdb.ensure_schema(c)

def U(name, email, pw, role, phone=None, lang=None, sid=None, subject=None, adv=None, sems="", dept="CSE", branch="AIML/DS"):
    c.execute("insert into users(name,email,password,plain,role,phone,lang,student_id,subject,is_advisor,adv_sem,sems,dept,branch) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
              (name, email, h(pw), pw, role, phone, lang, sid, subject, 1 if adv else 0, adv, sems, dept, branch))
ordn = lambda n: f"{n}{'st' if n == 1 else 'nd' if n == 2 else 'rd' if n == 3 else 'th'} Sem"
U("Admin", "admin@demo.com", "admin123", "admin", dept="ALL", branch="")
FN = "Nair Rao Bhat Kulkarni Shetty Hegde Joshi Menon Pillai Naik Gupta Das".split()
SUB = ["Maths", "Physics", "DBMS", "OS"]
for i, n in enumerate(FN, 1):
    adv = i if i <= 8 else None
    U(f"Prof. {n}", f"{n.lower()}@demo.com", f"{n.lower()}@fac{i}", "faculty", subject=SUB[i % 4], adv=adv,
      sems=str(i) if adv else f"{(i - 8)},{(i - 8) + 4}")
FIRST = "Aarav Diya Karthik Sneha Rohan Ananya Vikram Meera Arjun Kavya Imran Pooja Nikhil Riya Sahil Tara".split()
LAST = "Sharma Rao Iyer Reddy Mehta Gowda Singh Nair".split()
L = ["Hindi", "Kannada", "Tamil", "Telugu", "English", "Marathi"]
DEFAULT_ASSIGNMENTS = [
    ("CN", "Assignment 1: Network Layer & Addressing", "2026-11-05", "Analysis of IPv4 and IPv6 subnetting"),
    ("CV", "Assignment 2: Spatial Filters & Edge Detection", "2026-11-10", "Implement Sobel and Prewitt operators in Python"),
    ("TOC", "Assignment 3: Regular Expressions & DFA", "2026-11-15", "Conversion of NFA to equivalent DFA"),
    ("SE", "Assignment 4: Software Requirements & Use Cases", "2026-11-18", "Draft SRS document and UML diagrams"),
    ("RM", "Assignment 5: Literature Survey & Methodology", "2026-11-20", "Write a 2-page literature review on chosen domain")
]

asg_ids_by_sem = {}
for sem_num in range(1, 9):
    asg_ids_by_sem[sem_num] = []
    for sub, title, due, desc in DEFAULT_ASSIGNMENTS:
        cur = c.execute("insert into assignments(sem, subject, title, due_date, description, created_by, dept, branch) values(%s,%s,%s,%s,%s,%s,%s,%s) returning id",
                        (sem_num, sub, title, due, desc, "Faculty", "CSE", "AIML/DS"))
        asg_ids_by_sem[sem_num].append((cur.fetchone()["id"], sub, title, due))

N = 0
for sem in range(1, 9):
    for k in range(4):
        i = N; N += 1; n = f"{FIRST[i % 16]} {LAST[(5 * i + i // 16) % 8]}"
        rate = random.uniform(.55, .97); base = rate * 100 - 10
        usn_val = f"1BE22CS{N:03d}"
        c.execute("insert into students(id,name,roll,usn,class,sem,dept,branch) values(%s,%s,%s,%s,%s,%s,%s,%s)", (N, n, f"{sem}BE{k + 1:02d}", usn_val, f"{ordn(sem)} B.E", sem, "CSE", "AIML/DS"))
        U(f"Parent of {n}", f"parent{N}@demo.com", f"{n.split()[0].lower()}@{100 + N}", "parent", f"+9190000{N:05d}", L[N % 6], N)
        U(n, f"{usn_val.lower()}@student.edu", usn_val.lower(), "student", f"+9190000{N:05d}", L[N % 6], N)
        for s in ("CN", "CN Lab", "CV", "DV lab", "EVS", "RM", "SE", "TOC"):
            c.execute("insert into attendance(student_id,date,present,marked_by,subject) values(%s,current_date::text,1,'Faculty',%s)", (N, s))
        for s in SUB:
            for e in ("Internal 1", "Internal 2", "Internal 3"):
                c.execute("insert into marks(student_id,subject,exam,score) values(%s,%s,%s,%s)", (N, s, e, int(max(5, min(100, base + random.randint(-12, 12))))))
        for a_idx, (a_id, sub, title, due) in enumerate(asg_ids_by_sem.get(sem, [])):
            d_late = max(0, round(random.uniform(-1, 1) + (1 - rate) * 10))
            try:
                import datetime as dt_mod
                due_dt = dt_mod.datetime.strptime(due, "%Y-%m-%d").date()
                sub_dt = due_dt + dt_mod.timedelta(days=d_late)
                sub_str = sub_dt.strftime("%Y-%m-%d")
            except Exception:
                sub_str = due
            c.execute("insert into submissions(student_id, assignment_id, subject, title, due_date, submitted_date, days_late, status) values(%s,%s,%s,%s,%s,%s,%s,%s)",
                      (N, a_id, sub, title, due, sub_str, d_late, 'submitted'))
DEFAULT_TIMETABLE = [
    ('Mon', '09:00', 'CN Lab', "Renisha Ma'am"),
    ('Mon', '09:55', 'CN Lab', "Renisha Ma'am"),
    ('Mon', '10:50', 'Break', ''),
    ('Mon', '11:05', 'SE', 'S G Bagwath'),
    ('Mon', '12:00', 'TOC', 'Dr. J Anwar sir'),
    ('Mon', '12:55', 'Lunch', ''),
    ('Tue', '09:00', 'CV', "Veena Ma'am"),
    ('Tue', '09:55', 'CN', "Renisha Ma'am"),
    ('Tue', '10:50', 'Break', ''),
    ('Tue', '11:05', 'EVS', "Pratibha Ma'am"),
    ('Tue', '12:00', 'RM', 'Rafeeq Sir'),
    ('Tue', '12:55', 'Lunch', ''),
    ('Wed', '09:00', 'RM', 'Rafeeq Sir'),
    ('Wed', '09:55', 'CN', "Renisha Ma'am"),
    ('Wed', '10:50', 'Break', ''),
    ('Wed', '11:05', 'SE', 'S G Bagwath'),
    ('Wed', '12:55', 'Lunch', ''),
    ('Wed', '14:00', 'DV lab', "Sharadhi Ma'am"),
    ('Thu', '09:00', 'EVS', "Pratibha Ma'am"),
    ('Thu', '09:55', 'CN', "Renisha Ma'am"),
    ('Thu', '10:50', 'Break', ''),
    ('Thu', '11:05', 'TOC', 'Dr. J Anwar sir'),
    ('Thu', '12:00', 'SE', 'S G Bagwath'),
    ('Thu', '12:55', 'Lunch', ''),
    ('Thu', '14:00', 'RM', 'Rafeeq Sir'),
    ('Thu', '14:55', 'CV', "Veena Ma'am"),
    ('Fri', '09:00', 'CV', "Veena Ma'am"),
    ('Fri', '09:55', 'CN', "Renisha Ma'am"),
    ('Fri', '10:50', 'Break', ''),
    ('Fri', '11:05', 'TOC', 'Dr. J Anwar sir'),
    ('Fri', '12:55', 'Lunch', ''),
    ('Sat', '09:00', 'EVS', "Pratibha Ma'am"),
    ('Sat', '09:55', 'CN', "Renisha Ma'am"),
    ('Sat', '10:50', 'Break', '')
]
for sem in range(1, 9):
    for d, t, s, f in DEFAULT_TIMETABLE:
        c.execute("insert into timetable(sem,day,time,subject,faculty,dept,branch) values(%s,%s,%s,%s,%s,%s,%s)", (sem, d, t, s, f, "CSE", "AIML/DS"))
    c.execute("insert into announcements(sem,title,body,dept,branch) values(%s,%s,%s,%s,%s)", (sem, f"{ordn(sem)} internal schedule", "Internal 3 exams begin next Monday.", "CSE", "AIML/DS"))
c.execute("insert into messages(student_id,sender,body,faculty_id,parent_id) values(1,'Parent','Could you share the DBMS lab syllabus?',2,(select id from users where student_id=1 and role='parent' limit 1))")
c.execute("insert into leaves(student_id,reason,from_date,to_date) values(2,'Fever, doctor advised rest','2026-10-05','2026-10-07')")
c.execute("insert into leaves(student_id,reason,from_date,to_date) values(17,'Family function','2026-10-09','2026-10-10')")
c.execute("insert into settings(k, v) values('breaks','1') on conflict (k) do nothing")
c.execute("select setval(pg_get_serial_sequence('students','id'), coalesce((select max(id) from students), 1))")
c.commit()
c.close()
print("Neon PostgreSQL database ready.")
