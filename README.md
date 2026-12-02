# AI-Driven Early Intervention System for Educational Institutions
    early_intervention/
      backend/   Flask app, database logic, ML + AI code, .env (connection file)
      frontend/  templates (HTML) and static (CSS)

## Quick start
Windows: double-click `start.bat`. Mac/Linux: run `./start.sh`. Or run `python start_app.py` from this folder.
It installs the packages and creates the database on the first run, opens your browser, and starts the site.

## Manual run
    cd backend
    pip install -r requirements.txt
    python init_db.py
    python app.py          # http://127.0.0.1:5000

Edit `backend/.env` to change the database file, secret key, Gemini key and Twilio keys.
Logins: admin@demo.com/admin123 · parent1@demo.com/aarav@101 · nair@demo.com/nair@fac1 (Sem 1 advisor) · pillai@demo.com/pillai@fac9 (faculty, Sem 1 and 5).
All emails and passwords are listed on the admin "Users & logins" page.

## Run SQL queries in VS Code
1. In VS Code use File > Open Folder and open the `early_intervention` folder. Start the website once (`start.bat`) so `backend/portal.db` exists.
2. Open `backend/queries.sql` (or any .sql file) and type your query.
3. Press Ctrl+Shift+B. The result appears as a table in the terminal panel at the bottom.
Changes such as UPDATE and ALTER are saved to the database. Terminal alternative: `cd backend` then `python run_sql.py`.

## Datasets
See `backend/datasets/` (training_data.csv for the XGBoost model plus the demo data tables as CSV). `python export_datasets.py` rewrites them.
