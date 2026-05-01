-- PostgreSQL schema for College Event Statistics Portal.
-- The FastAPI app can create the same schema automatically with SQLAlchemy.
-- Version 1.1 adds university Excel import tracking and source-audit columns.

CREATE TABLE IF NOT EXISTS users (
  id BIGSERIAL PRIMARY KEY,
  email VARCHAR(255) UNIQUE NOT NULL,
  name VARCHAR(120) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(30) NOT NULL DEFAULT 'coordinator',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS departments (
  id BIGSERIAL PRIMARY KEY,
  code VARCHAR(20) UNIQUE NOT NULL,
  name VARCHAR(120) UNIQUE NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS event_categories (
  id BIGSERIAL PRIMARY KEY,
  name VARCHAR(80) UNIQUE NOT NULL,
  slug VARCHAR(80) UNIQUE NOT NULL,
  is_competitive_default BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS events (
  id BIGSERIAL PRIMARY KEY,
  name VARCHAR(200) NOT NULL,
  department_id BIGINT NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
  category_id BIGINT NOT NULL REFERENCES event_categories(id) ON DELETE RESTRICT,
  event_date DATE NOT NULL,
  semester VARCHAR(30) NOT NULL,
  venue VARCHAR(160) NOT NULL,
  description TEXT,
  organizer_name VARCHAR(160) NOT NULL,
  is_competition BOOLEAN NOT NULL DEFAULT FALSE,
  expected_audience INTEGER,
  created_by_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
  source_system VARCHAR(80),
  source_file VARCHAR(255),
  external_reference VARCHAR(255),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS participants (
  id BIGSERIAL PRIMARY KEY,
  participant_type VARCHAR(20) NOT NULL DEFAULT 'internal',
  name VARCHAR(160) NOT NULL,
  roll_number VARCHAR(50) UNIQUE,
  department_id BIGINT REFERENCES departments(id) ON DELETE SET NULL,
  year_of_study INTEGER,
  external_institution VARCHAR(180),
  email VARCHAR(255),
  phone VARCHAR(40),
  source_system VARCHAR(80),
  source_identifier VARCHAR(255),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS event_participants (
  id BIGSERIAL PRIMARY KEY,
  event_id BIGINT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  participant_id BIGINT NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
  attendance_status VARCHAR(30) NOT NULL DEFAULT 'registered',
  team_name VARCHAR(120),
  source_system VARCHAR(80),
  source_row_number INTEGER,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_event_participant_once UNIQUE (event_id, participant_id)
);

CREATE TABLE IF NOT EXISTS competition_results (
  id BIGSERIAL PRIMARY KEY,
  event_id BIGINT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  event_participant_id BIGINT NOT NULL REFERENCES event_participants(id) ON DELETE CASCADE,
  rank_position INTEGER NOT NULL,
  award_prize VARCHAR(160),
  remarks TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_result_per_event_participant UNIQUE (event_participant_id)
);

CREATE TABLE IF NOT EXISTS data_imports (
  id BIGSERIAL PRIMARY KEY,
  source_name VARCHAR(120) NOT NULL,
  source_file_name VARCHAR(255) NOT NULL,
  file_hash VARCHAR(64) UNIQUE NOT NULL,
  started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  finished_at TIMESTAMPTZ,
  status VARCHAR(30) NOT NULL DEFAULT 'running',
  rows_seen INTEGER NOT NULL DEFAULT 0,
  rows_imported INTEGER NOT NULL DEFAULT 0,
  rows_skipped INTEGER NOT NULL DEFAULT 0,
  message TEXT
);

CREATE TABLE IF NOT EXISTS raw_import_records (
  id BIGSERIAL PRIMARY KEY,
  data_import_id BIGINT NOT NULL REFERENCES data_imports(id) ON DELETE CASCADE,
  source_row_number INTEGER NOT NULL,
  hosting_department_name VARCHAR(160),
  event_name VARCHAR(200),
  participant_name VARCHAR(200),
  university_identifier VARCHAR(255),
  contact_number VARCHAR(40),
  participant_department_name VARCHAR(160),
  validation_status VARCHAR(30) NOT NULL DEFAULT 'accepted',
  validation_message TEXT,
  raw_payload TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_raw_import_record_row UNIQUE (data_import_id, source_row_number)
);

CREATE TABLE IF NOT EXISTS event_metrics (
  id BIGSERIAL PRIMARY KEY,
  event_id BIGINT UNIQUE REFERENCES events(id) ON DELETE CASCADE,
  participant_count INTEGER NOT NULL DEFAULT 0,
  internal_count INTEGER NOT NULL DEFAULT 0,
  external_count INTEGER NOT NULL DEFAULT 0,
  result_count INTEGER NOT NULL DEFAULT 0,
  generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS department_metrics (
  id BIGSERIAL PRIMARY KEY,
  department_id BIGINT UNIQUE REFERENCES departments(id) ON DELETE CASCADE,
  event_count INTEGER NOT NULL DEFAULT 0,
  participation_count INTEGER NOT NULL DEFAULT 0,
  unique_participants INTEGER NOT NULL DEFAULT 0,
  awards_count INTEGER NOT NULL DEFAULT 0,
  engagement_score NUMERIC(10,2) NOT NULL DEFAULT 0,
  generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS processing_runs (
  id BIGSERIAL PRIMARY KEY,
  started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  finished_at TIMESTAMPTZ,
  status VARCHAR(30) NOT NULL DEFAULT 'running',
  message TEXT,
  rows_changed INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS ix_events_date ON events(event_date);
CREATE INDEX IF NOT EXISTS ix_events_department ON events(department_id);
CREATE INDEX IF NOT EXISTS ix_events_category ON events(category_id);
CREATE INDEX IF NOT EXISTS ix_events_source_system ON events(source_system);
CREATE INDEX IF NOT EXISTS ix_events_external_reference ON events(external_reference);
CREATE INDEX IF NOT EXISTS ix_participants_roll ON participants(roll_number);
CREATE INDEX IF NOT EXISTS ix_participants_email ON participants(email);
CREATE INDEX IF NOT EXISTS ix_participants_source_system ON participants(source_system);
CREATE INDEX IF NOT EXISTS ix_participants_source_identifier ON participants(source_identifier);
CREATE INDEX IF NOT EXISTS ix_event_participants_event ON event_participants(event_id);
CREATE INDEX IF NOT EXISTS ix_event_participants_source_system ON event_participants(source_system);
CREATE INDEX IF NOT EXISTS ix_results_event ON competition_results(event_id);
CREATE INDEX IF NOT EXISTS ix_data_imports_file_hash ON data_imports(file_hash);
CREATE INDEX IF NOT EXISTS ix_raw_import_records_import ON raw_import_records(data_import_id);
