from datetime import datetime, timezone

from sqlalchemy import delete, distinct, func, select
from sqlalchemy.orm import Session

from ..database import SessionLocal, init_db
from ..models import (
    CompetitionResult,
    Department,
    DepartmentMetric,
    Event,
    EventMetric,
    EventParticipant,
    Participant,
    ProcessingRun,
)
from ..utils import normalize_code, normalize_name, normalize_roll, semester_from_date


def clean_and_recompute(db: Session) -> int:
    """Clean categorical fields and rebuild materialized metric tables.

    The function is idempotent: running it many times produces the same metrics.
    """
    rows_changed = 0

    for department in db.execute(select(Department)).scalars().all():
        new_code = normalize_code(department.code)
        new_name = normalize_name(department.name)
        if department.code != new_code or department.name != new_name:
            department.code = new_code
            department.name = new_name
            rows_changed += 1

    for participant in db.execute(select(Participant)).scalars().all():
        new_name = normalize_name(participant.name)
        new_roll = normalize_roll(participant.roll_number)
        new_type = (participant.participant_type or "internal").strip().lower()
        if participant.name != new_name or participant.roll_number != new_roll or participant.participant_type != new_type:
            participant.name = new_name
            participant.roll_number = new_roll
            participant.participant_type = new_type
            rows_changed += 1

    for event in db.execute(select(Event)).scalars().all():
        new_semester = semester_from_date(event.event_date)
        if event.semester != new_semester:
            event.semester = new_semester
            rows_changed += 1

    db.execute(delete(EventMetric))
    db.execute(delete(DepartmentMetric))
    db.flush()

    for event in db.execute(select(Event)).scalars().all():
        participant_count = db.scalar(select(func.count(EventParticipant.id)).where(EventParticipant.event_id == event.id)) or 0
        internal_count = db.scalar(
            select(func.count(EventParticipant.id))
            .join(Participant, Participant.id == EventParticipant.participant_id)
            .where(EventParticipant.event_id == event.id, Participant.participant_type == "internal")
        ) or 0
        external_count = db.scalar(
            select(func.count(EventParticipant.id))
            .join(Participant, Participant.id == EventParticipant.participant_id)
            .where(EventParticipant.event_id == event.id, Participant.participant_type == "external")
        ) or 0
        result_count = db.scalar(select(func.count(CompetitionResult.id)).where(CompetitionResult.event_id == event.id)) or 0
        db.add(
            EventMetric(
                event_id=event.id,
                participant_count=participant_count,
                internal_count=internal_count,
                external_count=external_count,
                result_count=result_count,
            )
        )
        rows_changed += 1

    department_rows = []
    for department in db.execute(select(Department)).scalars().all():
        event_ids = [
            row[0] for row in db.execute(select(Event.id).where(Event.department_id == department.id)).all()
        ]
        if event_ids:
            participation_count = db.scalar(
                select(func.count(EventParticipant.id)).where(EventParticipant.event_id.in_(event_ids))
            ) or 0
            unique_participants = db.scalar(
                select(func.count(distinct(EventParticipant.participant_id))).where(EventParticipant.event_id.in_(event_ids))
            ) or 0
            awards_count = db.scalar(select(func.count(CompetitionResult.id)).where(CompetitionResult.event_id.in_(event_ids))) or 0
        else:
            participation_count = unique_participants = awards_count = 0
        department_rows.append(
            {
                "department_id": department.id,
                "event_count": len(event_ids),
                "participation_count": participation_count,
                "unique_participants": unique_participants,
                "awards_count": awards_count,
            }
        )

    max_events = max((row["event_count"] for row in department_rows), default=0) or 1
    max_unique = max((row["unique_participants"] for row in department_rows), default=0) or 1
    max_awards = max((row["awards_count"] for row in department_rows), default=0) or 1

    for row in department_rows:
        engagement_score = round(
            40 * (row["event_count"] / max_events)
            + 40 * (row["unique_participants"] / max_unique)
            + 20 * (row["awards_count"] / max_awards),
            2,
        )
        db.add(DepartmentMetric(**row, engagement_score=engagement_score))
        rows_changed += 1

    return rows_changed


def run_processing() -> None:
    init_db()
    db = SessionLocal()
    run = ProcessingRun(status="running")
    db.add(run)
    db.commit()
    try:
        rows_changed = clean_and_recompute(db)
        run.status = "success"
        run.finished_at = datetime.now(timezone.utc)
        run.rows_changed = rows_changed
        run.message = f"Recomputed metrics. Rows touched: {rows_changed}."
        db.commit()
        print(run.message)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        run.status = "failed"
        run.finished_at = datetime.now(timezone.utc)
        run.message = str(exc)
        db.add(run)
        db.commit()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    run_processing()
