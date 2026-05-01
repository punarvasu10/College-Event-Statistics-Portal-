# Architecture

## Architecture decision

This project uses a Python FastAPI monolith because the assignment requires a working web portal, Python data processing and dashboard views. A monolith is simpler to deploy on a free web-service platform and still keeps clean layers:

- `app/routers`: web routes and JSON analytics API.
- `app/models.py`: normalized SQLAlchemy ORM schema.
- `app/importers`: university-provided Excel import pipeline.
- `app/services`: analytics query/service layer.
- `app/processing`: repeatable data cleaning and metric recomputation pipeline.
- `app/templates`: server-rendered UI.
- `db`: SQL scripts for schema and analytical queries.

## Dataset decision

The university-provided workbook is not a flat table. It has section rows for hosting schools, event rows, and then student detail rows. The importer converts this workbook into normalized tables instead of reading it directly in the dashboard.

This is the selected design because it allows dashboards to use both:

1. Existing registrations imported from the university Excel file.
2. New records entered later through the portal.

The raw Excel rows are stored in `raw_import_records` for traceability and data quality review. Clean dashboard data is stored in `events`, `participants` and `event_participants`.

## Deployment architecture

```text
Browser / evaluator
        |
        v
Render Free Web Service
FastAPI + Gunicorn + Uvicorn worker
        |
        v
Neon Free PostgreSQL database
        |
        v
Normalized tables + raw import audit tables
```

## Local import flow

```text
OJAS_2K26_student_list_synthetic-data.xlsx
        |
        v
app/importers/university_excel.py
        |
        v
data_imports + raw_import_records
        |
        v
departments + event_categories + events + participants + event_participants
        |
        v
app/processing/run.py recomputes metrics
        |
        v
dashboard charts and SQL analytics
```

## ER diagram

```mermaid
erDiagram
    USERS ||--o{ EVENTS : creates
    DEPARTMENTS ||--o{ EVENTS : hosts
    DEPARTMENTS ||--o{ PARTICIPANTS : student_school
    EVENT_CATEGORIES ||--o{ EVENTS : classifies
    EVENTS ||--o{ EVENT_PARTICIPANTS : has
    PARTICIPANTS ||--o{ EVENT_PARTICIPANTS : registers
    EVENTS ||--o{ COMPETITION_RESULTS : has
    EVENT_PARTICIPANTS ||--o| COMPETITION_RESULTS : wins
    EVENTS ||--o| EVENT_METRICS : summarized_by
    DEPARTMENTS ||--o| DEPARTMENT_METRICS : summarized_by
    DATA_IMPORTS ||--o{ RAW_IMPORT_RECORDS : stores

    USERS {
      int id PK
      string email UK
      string name
      string role
    }
    DEPARTMENTS {
      int id PK
      string code UK
      string name UK
    }
    EVENT_CATEGORIES {
      int id PK
      string name UK
      string slug UK
      boolean is_competitive_default
    }
    EVENTS {
      int id PK
      string name
      int department_id FK
      int category_id FK
      date event_date
      string semester
      string venue
      boolean is_competition
      int created_by_id FK
      string source_system
      string source_file
      string external_reference
    }
    PARTICIPANTS {
      int id PK
      string participant_type
      string name
      string roll_number UK
      int department_id FK
      int year_of_study
      string external_institution
      string email
      string phone
      string source_system
      string source_identifier
    }
    EVENT_PARTICIPANTS {
      int id PK
      int event_id FK
      int participant_id FK
      string attendance_status
      string team_name
      string source_system
      int source_row_number
    }
    COMPETITION_RESULTS {
      int id PK
      int event_id FK
      int event_participant_id FK
      int rank_position
      string award_prize
    }
    DATA_IMPORTS {
      int id PK
      string source_name
      string source_file_name
      string file_hash UK
      string status
      int rows_seen
      int rows_imported
      int rows_skipped
    }
    RAW_IMPORT_RECORDS {
      int id PK
      int data_import_id FK
      int source_row_number
      string hosting_department_name
      string event_name
      string participant_name
      string university_identifier
      string contact_number
      string participant_department_name
      string validation_status
    }
```

## Security notes

- Credentials are environment variables, not source code.
- Passwords are hashed with Argon2.
- Session cookies are signed.
- Mutating form requests use CSRF tokens.
- Public dashboard pages are read-only; data-entry routes require coordinator login.
- Do not publish real student data unless faculty approval and anonymization rules are clear.
