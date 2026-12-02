"""Interactive SQL shell for Neon PostgreSQL. Type 'tables' to list tables, 'exit' to quit."""
import pgdb

c = pgdb.connect()
print("Connected to Neon PostgreSQL\nExamples:  tables   |   select * from users;   |   select name from users where id = 1;\nType exit to quit.\n")
while True:
    try: s = input("sql> ").strip()
    except (EOFError, KeyboardInterrupt): break
    if not s: continue
    if s.lower() in ("exit", "quit"): break
    if s.lower() == "tables":
        s = "select tablename as table_name from pg_tables where schemaname='public' order by tablename"
    if not s.lower().startswith(("select", "with", "explain")) and input("This changes data. Type yes to confirm: ").strip().lower() != "yes":
        print("Cancelled\n"); continue
    try:
        cur = c.execute(s.rstrip(";"))
        rows = cur.fetchall() if cur.description else []
        cols = [d[0] for d in (cur.description or [])]
    except Exception as e:
        c.rollback(); print("Error:", e, "\n"); continue
    if not cols: c.commit(); print(f"OK, {cur.rowcount} row(s) changed and saved\n"); continue
    vals = [[r[col] for col in cols] for r in rows[:200]]
    w = [min(40, max(len(str(x)) for x in [cols[i]] + [r[i] for r in vals])) for i in range(len(cols))]
    f = lambda r: " | ".join(str(v)[:40].ljust(w[i]) for i, v in enumerate(r))
    print(f(cols)); print("-+-".join("-" * x for x in w))
    for r in vals: print(f(r))
    print(f"({len(rows)} row{'s' if len(rows) != 1 else ''}{', showing first 200' if len(rows) > 200 else ''})\n")
c.close()
