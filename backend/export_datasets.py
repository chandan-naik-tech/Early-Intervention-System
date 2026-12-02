"""Writes the dataset files to backend/datasets/ :
   training_data.csv (model training data) and one CSV per database table from Neon PostgreSQL.
   Run:  python export_datasets.py"""
import csv, os
import config, pgdb, ml

OUT = os.path.join(config.BASE, "datasets"); os.makedirs(OUT, exist_ok=True)
if not os.path.exists(ml.DATA):
    X, y = ml.synthetic()
    with open(ml.DATA, "w", newline="") as f:
        w = csv.writer(f); w.writerow(ml.COLUMNS)
        for x, t in zip(X, y): w.writerow([round(float(v), 2) for v in (*x, t)])
    print("training_data.csv written (2000 rows)")

if config.DATABASE_URL:
    c = pgdb.connect()
    for t in ("students", "attendance", "marks", "assignments", "submissions", "timetable", "leaves", "announcements"):   # users is left out (it holds logins)
        cur = c.execute(f"select * from {t}"); rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        with open(os.path.join(OUT, f"{t}.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(cols)
            for r in rows:
                w.writerow([r[col] for col in cols])
        print(f"{t}.csv written ({len(rows)} rows)")
    c.close()
else:
    print("DATABASE_URL not set, so only training_data.csv was checked.")
