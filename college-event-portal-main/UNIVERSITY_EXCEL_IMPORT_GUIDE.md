# University Excel Import Guide

This project now includes the university-provided file:

```text
data/OJAS_2K26_student_list_synthetic-data.xlsx
```

The dashboard should not read this Excel file directly. Instead, the Excel file is imported into the normalized database tables. After import, the dashboard automatically combines the Excel data and any new records entered through the web app.

## First-time local setup

From the project folder in VS Code terminal:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python -m app.cli init-db
python -m app.cli import-university-excel
uvicorn app.main:app --reload
```

Open:

```text
http://127.0.0.1:8000
```

Login:

```text
Email: admin@example.com
Password: Admin@12345
```

## Commands to remember

Re-import the university Excel file:

```powershell
python -m app.cli import-university-excel
```

Recompute metrics only:

```powershell
python -m app.cli process
```

Start the app:

```powershell
uvicorn app.main:app --reload
```

## What should appear after import

The import should create approximately:

```text
30 OJAS 2K26 events
656 participation rows
6 university school sections
```

The exact number of unique participants may be lower than 656 because some students participate in multiple events and are reused by email/roll/source identity.

## Render deployment setting

For Render, add this environment variable so the university Excel data imports automatically during deployment:

```text
IMPORT_UNIVERSITY_EXCEL_ON_STARTUP=true
```

Also add:

```text
UNIVERSITY_EXCEL_PATH=data/OJAS_2K26_student_list_synthetic-data.xlsx
SEED_SAMPLE_DATA=false
```

## Important note

The uploaded file name says synthetic data. If this file is replaced with real student data later, do not push it to a public GitHub repository unless the university explicitly approves it.
