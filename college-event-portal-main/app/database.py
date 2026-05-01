from collections.abc import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

settings = get_settings()
SQLALCHEMY_DATABASE_URL = settings.sqlalchemy_database_url

connect_args: dict[str, object] = {}
if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):  # noqa: ANN001, ARG001
    if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _table_columns(table_name: str) -> set[str]:
    try:
        return {column["name"] for column in inspect(engine).get_columns(table_name)}
    except Exception:  # noqa: BLE001
        return set()


def _add_column_if_missing(table_name: str, column_name: str, ddl_fragment: str) -> None:
    if column_name in _table_columns(table_name):
        return
    with engine.begin() as connection:
        connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {ddl_fragment}"))


def _create_index_if_missing(index_name: str, ddl: str) -> None:
    with engine.begin() as connection:
        connection.execute(text(ddl))


def ensure_schema_compatibility() -> None:
    additions = [
        ("events", "source_system", "VARCHAR(80)"),
        ("events", "source_file", "VARCHAR(255)"),
        ("events", "external_reference", "VARCHAR(255)"),
        ("participants", "phone", "VARCHAR(40)"),
        ("participants", "source_system", "VARCHAR(80)"),
        ("participants", "source_identifier", "VARCHAR(255)"),
        ("event_participants", "source_system", "VARCHAR(80)"),
        ("event_participants", "source_row_number", "INTEGER"),
    ]
    for table_name, column_name, ddl_fragment in additions:
        _add_column_if_missing(table_name, column_name, ddl_fragment)

    indexes = [
        ("ix_events_source_system", "CREATE INDEX IF NOT EXISTS ix_events_source_system ON events(source_system)"),
        ("ix_events_external_reference", "CREATE INDEX IF NOT EXISTS ix_events_external_reference ON events(external_reference)"),
        ("ix_participants_email", "CREATE INDEX IF NOT EXISTS ix_participants_email ON participants(email)"),
        ("ix_participants_source_system", "CREATE INDEX IF NOT EXISTS ix_participants_source_system ON participants(source_system)"),
        (
            "ix_participants_source_identifier",
            "CREATE INDEX IF NOT EXISTS ix_participants_source_identifier ON participants(source_identifier)",
        ),
        (
            "ix_event_participants_source_system",
            "CREATE INDEX IF NOT EXISTS ix_event_participants_source_system ON event_participants(source_system)",
        ),
    ]
    for index_name, ddl in indexes:
        _create_index_if_missing(index_name, ddl)


def init_db() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    ensure_schema_compatibility()
