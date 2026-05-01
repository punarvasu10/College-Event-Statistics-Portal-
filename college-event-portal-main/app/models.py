from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), default="coordinator", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    events_created: Mapped[list["Event"]] = relationship(back_populates="created_by")


class Department(TimestampMixin, Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)

    events: Mapped[list["Event"]] = relationship(back_populates="department")
    participants: Mapped[list["Participant"]] = relationship(back_populates="department")
    metric: Mapped["DepartmentMetric | None"] = relationship(back_populates="department", uselist=False)


class EventCategory(TimestampMixin, Base):
    __tablename__ = "event_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    is_competitive_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    events: Mapped[list["Event"]] = relationship(back_populates="category")


class Event(TimestampMixin, Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), index=True, nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("event_categories.id", ondelete="RESTRICT"), index=True, nullable=False)
    event_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    semester: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    venue: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    organizer_name: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    is_competition: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expected_audience: Mapped[int | None] = mapped_column(Integer)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    source_system: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    source_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_reference: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)

    department: Mapped[Department] = relationship(back_populates="events")
    category: Mapped[EventCategory] = relationship(back_populates="events")
    created_by: Mapped[User | None] = relationship(back_populates="events_created")
    participants: Mapped[list["EventParticipant"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
    results: Mapped[list["CompetitionResult"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
    metric: Mapped["EventMetric | None"] = relationship(back_populates="event", uselist=False)


class Participant(TimestampMixin, Base):
    __tablename__ = "participants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    participant_type: Mapped[str] = mapped_column(String(20), default="internal", nullable=False)
    name: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    roll_number: Mapped[str | None] = mapped_column(String(50), unique=True, index=True, nullable=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    year_of_study: Mapped[int | None] = mapped_column(Integer, nullable=True)
    external_institution: Mapped[str | None] = mapped_column(String(180), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_system: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    source_identifier: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)

    department: Mapped[Department | None] = relationship(back_populates="participants")
    event_links: Mapped[list["EventParticipant"]] = relationship(back_populates="participant")


class EventParticipant(TimestampMixin, Base):
    __tablename__ = "event_participants"
    __table_args__ = (UniqueConstraint("event_id", "participant_id", name="uq_event_participant_once"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False)
    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id", ondelete="CASCADE"), index=True, nullable=False)
    attendance_status: Mapped[str] = mapped_column(String(30), default="registered", nullable=False)
    team_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_system: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    source_row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)

    event: Mapped[Event] = relationship(back_populates="participants")
    participant: Mapped[Participant] = relationship(back_populates="event_links")
    result: Mapped["CompetitionResult | None"] = relationship(back_populates="event_participant", uselist=False)


class CompetitionResult(TimestampMixin, Base):
    __tablename__ = "competition_results"
    __table_args__ = (UniqueConstraint("event_participant_id", name="uq_result_per_event_participant"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False)
    event_participant_id: Mapped[int] = mapped_column(
        ForeignKey("event_participants.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rank_position: Mapped[int] = mapped_column(Integer, nullable=False)
    award_prize: Mapped[str | None] = mapped_column(String(160), nullable=True)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    event: Mapped[Event] = relationship(back_populates="results")
    event_participant: Mapped[EventParticipant] = relationship(back_populates="result")


class DataImport(Base):
    __tablename__ = "data_imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    source_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="running", nullable=False)
    rows_seen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_imported: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)

    records: Mapped[list["RawImportRecord"]] = relationship(
        back_populates="data_import", cascade="all, delete-orphan", passive_deletes=True
    )


class RawImportRecord(Base):
    __tablename__ = "raw_import_records"
    __table_args__ = (UniqueConstraint("data_import_id", "source_row_number", name="uq_raw_import_record_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    data_import_id: Mapped[int] = mapped_column(ForeignKey("data_imports.id", ondelete="CASCADE"), index=True, nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    hosting_department_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    event_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    participant_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    university_identifier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    participant_department_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(30), default="accepted", nullable=False)
    validation_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    data_import: Mapped[DataImport] = relationship(back_populates="records")


class EventMetric(Base):
    __tablename__ = "event_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), unique=True, index=True)
    participant_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    internal_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    external_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    result_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    event: Mapped[Event] = relationship(back_populates="metric")


class DepartmentMetric(Base):
    __tablename__ = "department_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), unique=True, index=True)
    event_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    participation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unique_participants: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    awards_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    engagement_score: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    department: Mapped[Department] = relationship(back_populates="metric")


class ProcessingRun(Base):
    __tablename__ = "processing_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="running", nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    rows_changed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
