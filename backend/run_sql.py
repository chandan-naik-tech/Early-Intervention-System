"""Runs every SQL statement in a .sql file against Neon PostgreSQL and prints each result as a table.
Usage:  python run_sql.py [file.sql]      (default file: queries.sql)"""
import sys, os, config, pgdb

f = sys.argv[1] if len(sys.argv) > 1 else os.path.join(config.BASE, "queries.sql")
c = pgdb.connect()

def show(cols, rows):
    if not rows:
        print("(0 rows)\n")
        return
    vals = [[r[col] for col in cols] for r in rows]
    w = [min(40, max(len(str(x)) for x in [cols[i]] + [r[i] for r in vals])) for i in range(len(cols))]
    line = "+" + "+".join("-" * (x + 2) for x in w) + "+"
    row = lambda r: "| " + " | ".join(str(v)[:40].ljust(w[i]) for i, v in enumerate(r)) + " |"
    print(line); print(row(cols)); print(line)
    for r in vals: print(row(r))
    print(line); print(f"{len(rows)} row(s)\n")

def run(stmt):
    if all(not l.strip() or l.strip().startswith("--") for l in stmt.splitlines()): return
    print(">", " ".join(l.strip() for l in stmt.splitlines() if l.strip() and not l.strip().startswith("--")))
    try:
        cur = c.execute(stmt)
        if cur.description: show([d[0] for d in cur.description], cur.fetchall())
        else: c.commit(); print(f"OK, {cur.rowcount} row(s) changed and saved.\n")
    except Exception as e:
        c.rollback(); print("Error:", e, "\n")

buf = ""
for line in open(f, encoding="utf-8").read().splitlines(True):
    buf += line
    if ";" in line and not line.strip().startswith("--"):
        run(buf); buf = ""
if buf.strip(): run(buf)
c.close()
