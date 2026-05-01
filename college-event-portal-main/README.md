# College Event Statistics Portal

Production-quality Python implementation of the university mini-project use case: a centralized event intelligence portal with data entry, relational storage, Python cleaning, SQL analytics, dashboard visualizations and university-provided Excel data import.

## Version 1.1 update

This version includes support for the university-provided workbook:

```text
data/OJAS_2K26_student_list_synthetic-data.xlsx
```

The Excel file is imported into the same normalized database tables used by the portal. That means dashboards combine:

1. OJAS 2K26 registrations imported from the university Excel workbook.
2. New events, participants and results entered later through the web portal.

The raw Excel rows are also preserved in audit tables so faculty can see what was imported and identify data quality issues.

## Selected free services

- **Cloud database:** Neon PostgreSQL Free Plan.
- **Application hosting:** Render Free Web Service.

These were selected from the assignment's recommended options because the project requires relational database design and SQL. Neon provides hosted PostgreSQL, and Render provides a simple free Python web-service deployment path.

## Features

- Event entry portal for departments/schools, categories, event dates, venue, organizer and competition flag.
- Participant registration for internal and external participants.
- Competition results with rank and award/prize.
- OJAS 2K26 Excel importer for the university-provided workbook.
- Raw import audit tables: `data_imports` and `raw_import_records`.
- Normalized relational schema with primary keys, foreign keys and derived metric tables.
- Dashboard charts for hosting school events, event categories, student school participation, data source mix, monthly events and internal/external participation.
- Composite Department Engagement Score beyond raw counts.
- Student search by roll number, university email ID or name.
- Python data cleaning and metric recomputation pipeline.
- SQL scripts for schema creation and analytical queries.
- Environment-based configuration suitable for cloud deployment.

## Local quick start with university Excel data

Windows PowerShell commands:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python -m app.cli init-db
python -m app.cli import-university-excel
uvicorn app.main:app --reload
```

If PowerShell blocks virtual environment activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

Open:

```text
http://127.0.0.1:8000
```

Default local admin from `.env.example`:

- Email: `admin@example.com`
- Password: `Admin@12345`

Change these before deployment.

## What the Excel importer does

The workbook is section-based, not a simple flat table. The importer reads:

- School section rows, for example `School of Engineering`.
- Event section rows, for example `1. Website & App Development`.
- Student detail rows with name, university mail ID, contact number and school.

The importer converts the workbook into:

- `departments`: university schools and existing engineering departments.
- `event_categories`: inferred event categories such as Performing Arts, Literary, Fine Arts, Sports and Technical.
- `events`: one OJAS 2K26 event per Excel event section.
- `participants`: unique students or registration identities.
- `event_participants`: registration rows for each student/event.
- `data_imports`: import run summary.
- `raw_import_records`: one raw record per Excel data row.

Because the university file has no actual event date or venue column, the app uses these configurable defaults:

```env
OJAS_DEFAULT_EVENT_DATE=2026-03-01
OJAS_DEFAULT_VENUE=OJAS 2K26 Venue - To be updated
```

If the university provides the real OJAS date or venue later, update `.env`, delete/recreate the local database, or update the event records through the database.

## Import command

The default import command reads the workbook from `.env`:

```powershell
python -m app.cli import-university-excel
```

You can also pass the workbook path explicitly:

```powershell
python -m app.cli import-university-excel data/OJAS_2K26_student_list_synthetic-data.xlsx
```

The import is idempotent. Running it again updates existing imported records instead of duplicating event registrations.

## Optional sample seed data

The university Excel file is now the primary dataset. In `.env.example`, sample seed data is disabled:

```env
SEED_SAMPLE_DATA=false
```

If you want extra demo data, set:

```env
SEED_SAMPLE_DATA=true
```

Then run:

```powershell
python -m app.cli seed
```

## Neon PostgreSQL signup and setup

1. Go to Neon and create a free account.
2. Click **New Project**.
3. Choose PostgreSQL, a region close to your app users, and the default database name.
4. Open the project dashboard and copy the **Connection string**.
5. Keep `?sslmode=require` in the URL.
6. Store it as the `DATABASE_URL` environment variable in Render.

Example format:

```text
postgresql://neondb_owner:PASSWORD@ep-example.ap-south-1.aws.neon.tech/neondb?sslmode=require
```

The app automatically converts `postgresql://` or `postgres://` to SQLAlchemy's `postgresql+psycopg://` dialect internally.

## Render signup and deployment

1. Push this folder to a public GitHub repository.
2. Sign up for Render and connect your GitHub account.
3. Click **New +** then **Web Service**.
4. Select your GitHub repository.
5. Use these settings:
   - Runtime: `Python 3`
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn -k uvicorn.workers.UvicornWorker app.main:app`
   - Instance type: `Free`
6. Add environment variables:

```text
APP_ENV=production
DATABASE_URL=<your Neon PostgreSQL connection string>
SESSION_SECRET=<a long random string>
AUTO_CREATE_TABLES=true
SEED_SAMPLE_DATA=false
UNIVERSITY_EXCEL_PATH=data/OJAS_2K26_student_list_synthetic-data.xlsx
IMPORT_UNIVERSITY_EXCEL_ON_STARTUP=true
OJAS_DEFAULT_EVENT_DATE=2026-03-01
OJAS_DEFAULT_VENUE=OJAS 2K26 Venue - To be updated
BOOTSTRAP_ADMIN_EMAIL=<your admin email>
BOOTSTRAP_ADMIN_PASSWORD=<strong password>
BOOTSTRAP_ADMIN_NAME=Portal Administrator
```

7. Click **Create Web Service**.
8. Wait for the build to finish. Render gives you a public URL ending in `onrender.com`.
9. Log in with the bootstrap admin credentials and start entering additional data.

The startup import is safe for the student demo because the imported event registrations are upserted. For a long-running production app, prefer controlled imports from the CLI instead of importing on every startup.

## Data processing pipeline

Run this locally or in an environment that can reach the database:

```bash
python -m app.cli process
```

It standardizes department codes, participant names, roll numbers and semesters, then rebuilds event and department metric tables idempotently.

## Important privacy note

The uploaded workbook file name says synthetic data. If you later replace it with real student data, do not publish confidential student names, roll numbers, contact numbers or results in a public GitHub repository or public web app unless your faculty coordinator explicitly approves it. Use anonymized sample data for public evaluation when in doubt.

## Project structure

```text
app/
  main.py                 FastAPI application factory
  config.py               environment settings
  database.py             SQLAlchemy engine/session and schema compatibility upgrades
  models.py               normalized relational schema and import audit tables
  importers/              university Excel importer
  routers/                web pages and JSON API
  services/               analytics service layer
  processing/             cleaning and metric pipeline
  templates/              Jinja2 pages
  static/                 CSS and dashboard JavaScript
data/
  OJAS_2K26_student_list_synthetic-data.xlsx
                           university-provided synthetic workbook used for demo import
db/
  schema.sql              PostgreSQL DDL
  analytics_queries.sql   required analytical SQL queries
docs/
  architecture.md         architecture and ER diagram
```

## Production limitations of the free tier

The chosen services are excellent for demos and student submissions. For production institutional usage, move to paid tiers, configure formal migrations, automated backups, custom domain, monitoring and stricter access controls.
