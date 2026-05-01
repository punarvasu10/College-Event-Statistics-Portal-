from dataclasses import dataclass
from datetime import date

from sqlalchemy import Select, distinct, func, select
from sqlalchemy.orm import Session

from ..models import (
    CompetitionResult,
    DataImport,
    Department,
    Event,
    EventCategory,
    EventParticipant,
    Participant,
    RawImportRecord,
)


@dataclass
class AnalyticsFilters:
    department_id: int | None = None
    category_id: int | None = None
    start_date: date | None = None
    end_date: date | None = None


def _event_conditions(filters: AnalyticsFilters) -> list[object]:
    conditions: list[object] = []
    if filters.department_id:
        conditions.append(Event.department_id == filters.department_id)
    if filters.category_id:
        conditions.append(Event.category_id == filters.category_id)
    if filters.start_date:
        conditions.append(Event.event_date >= filters.start_date)
    if filters.end_date:
        conditions.append(Event.event_date <= filters.end_date)
    return conditions


def _apply_event_filters(stmt: Select, filters: AnalyticsFilters) -> Select:
    conditions = _event_conditions(filters)
    if conditions:
        stmt = stmt.where(*conditions)
    return stmt


def _event_ids(db: Session, filters: AnalyticsFilters) -> list[int]:
    stmt = _apply_event_filters(select(Event.id), filters)
    return [row[0] for row in db.execute(stmt).all()]


def _safe_in(column, values: list[int]):  # noqa: ANN001, ANN202
    if not values:
        return column.in_([-1])
    return column.in_(values)


def get_dashboard_data(db: Session, filters: AnalyticsFilters) -> dict[str, object]:
    event_ids = _event_ids(db, filters)

    total_events = len(event_ids)
    participation_count = db.scalar(
        select(func.count(EventParticipant.id)).where(_safe_in(EventParticipant.event_id, event_ids))
    ) or 0
    unique_participants = db.scalar(
        select(func.count(distinct(EventParticipant.participant_id))).where(_safe_in(EventParticipant.event_id, event_ids))
    ) or 0
    awards_count = db.scalar(
        select(func.count(CompetitionResult.id)).where(_safe_in(CompetitionResult.event_id, event_ids))
    ) or 0
    department_count = db.scalar(
        select(func.count(distinct(Event.department_id))).where(_safe_in(Event.id, event_ids))
    ) or 0
    imported_excel_rows = db.scalar(select(func.count(RawImportRecord.id))) or 0
    successful_imports = db.scalar(select(func.count(DataImport.id)).where(DataImport.status == "success")) or 0

    events_by_department = [
        {"label": label, "value": value}
        for label, value in db.execute(
            _apply_event_filters(
                select(Department.code, func.count(Event.id))
                .join(Event, Event.department_id == Department.id)
                .group_by(Department.code)
                .order_by(func.count(Event.id).desc(), Department.code),
                filters,
            )
        ).all()
    ]

    participation_by_category = [
        {"label": label, "value": value}
        for label, value in db.execute(
            _apply_event_filters(
                select(EventCategory.name, func.count(EventParticipant.id))
                .join(Event, Event.category_id == EventCategory.id)
                .join(EventParticipant, EventParticipant.event_id == Event.id)
                .group_by(EventCategory.name)
                .order_by(func.count(EventParticipant.id).desc(), EventCategory.name),
                filters,
            )
        ).all()
    ]

    internal_external = [
        {"label": label.title(), "value": value}
        for label, value in db.execute(
            select(Participant.participant_type, func.count(EventParticipant.id))
            .join(EventParticipant, EventParticipant.participant_id == Participant.id)
            .where(_safe_in(EventParticipant.event_id, event_ids))
            .group_by(Participant.participant_type)
        ).all()
    ]

    source_label = func.coalesce(EventParticipant.source_system, Event.source_system, "manual")
    data_source_mix = [
        {"label": _pretty_source(label), "value": value}
        for label, value in db.execute(
            select(source_label, func.count(EventParticipant.id))
            .select_from(EventParticipant)
            .join(Event, Event.id == EventParticipant.event_id)
            .where(_safe_in(EventParticipant.event_id, event_ids))
            .group_by(source_label)
            .order_by(func.count(EventParticipant.id).desc())
        ).all()
    ]

    participant_department_label = func.coalesce(Department.code, "External")
    participation_by_student_department = [
        {"label": label, "value": value}
        for label, value in db.execute(
            select(participant_department_label, func.count(EventParticipant.id))
            .select_from(EventParticipant)
            .join(Participant, Participant.id == EventParticipant.participant_id)
            .outerjoin(Department, Department.id == Participant.department_id)
            .where(_safe_in(EventParticipant.event_id, event_ids))
            .group_by(participant_department_label)
            .order_by(func.count(EventParticipant.id).desc(), participant_department_label)
        ).all()
    ]

    semester_trends = [
        {"label": label, "value": value}
        for label, value in db.execute(
            _apply_event_filters(
                select(Event.semester, func.count(Event.id))
                .group_by(Event.semester)
                .order_by(Event.semester),
                filters,
            )
        ).all()
    ]

    event_dates = db.execute(_apply_event_filters(select(Event.event_date), filters)).scalars().all()
    month_counts: dict[str, int] = {}
    for event_date in event_dates:
        key = event_date.strftime("%Y-%m")
        month_counts[key] = month_counts.get(key, 0) + 1
    monthly_events = [{"label": key, "value": month_counts[key]} for key in sorted(month_counts)]

    upcoming_events = db.execute(
        _apply_event_filters(
            select(Event).where(Event.event_date >= date.today()).order_by(Event.event_date.asc()).limit(5), filters
        )
    ).scalars().all()
    recent_events = db.execute(
        _apply_event_filters(
            select(Event).where(Event.event_date < date.today()).order_by(Event.event_date.desc()).limit(5), filters
        )
    ).scalars().all()

    top_performers = [
        {
            "name": name,
            "roll_number": roll_number or "-",
            "department": dept_code or "External",
            "awards": awards,
        }
        for name, roll_number, dept_code, awards in db.execute(
            select(
                Participant.name,
                Participant.roll_number,
                Department.code,
                func.count(CompetitionResult.id).label("awards"),
            )
            .join(EventParticipant, EventParticipant.participant_id == Participant.id)
            .join(CompetitionResult, CompetitionResult.event_participant_id == EventParticipant.id)
            .join(Event, Event.id == CompetitionResult.event_id)
            .outerjoin(Department, Department.id == Participant.department_id)
            .where(_safe_in(Event.id, event_ids))
            .group_by(Participant.id, Participant.name, Participant.roll_number, Department.code)
            .order_by(func.count(CompetitionResult.id).desc(), Participant.name)
            .limit(10)
        ).all()
    ]

    engagement = _department_engagement(db, filters)
    recent_imports = db.execute(select(DataImport).order_by(DataImport.started_at.desc()).limit(3)).scalars().all()

    return {
        "cards": {
            "total_events": total_events,
            "participation_count": participation_count,
            "unique_participants": unique_participants,
            "awards_count": awards_count,
            "department_count": department_count,
            "imported_excel_rows": imported_excel_rows,
            "successful_imports": successful_imports,
        },
        "charts": {
            "events_by_department": events_by_department,
            "participation_by_category": participation_by_category,
            "internal_external": internal_external,
            "semester_trends": semester_trends,
            "monthly_events": monthly_events,
            "data_source_mix": data_source_mix,
            "participation_by_student_department": participation_by_student_department,
        },
        "engagement": engagement,
        "top_performers": top_performers,
        "upcoming_events": upcoming_events,
        "recent_events": recent_events,
        "recent_imports": recent_imports,
    }


def _pretty_source(source: str | None) -> str:
    if not source:
        return "Manual Entry"
    if source == "OJAS_2K26_UNIVERSITY_EXCEL":
        return "University Excel"
    if source == "sample":
        return "Sample Seed Data"
    return source.replace("_", " ").title()


def _department_engagement(db: Session, filters: AnalyticsFilters) -> list[dict[str, object]]:
    rows = []
    dept_stmt = select(Department).order_by(Department.code)
    if filters.department_id:
        dept_stmt = dept_stmt.where(Department.id == filters.department_id)
    departments = db.execute(dept_stmt).scalars().all()
    for department in departments:
        dept_filters = AnalyticsFilters(
            department_id=department.id,
            category_id=filters.category_id,
            start_date=filters.start_date,
            end_date=filters.end_date,
        )
        ids = _event_ids(db, dept_filters)
        event_count = len(ids)
        participation_count = db.scalar(
            select(func.count(EventParticipant.id)).where(_safe_in(EventParticipant.event_id, ids))
        ) or 0
        unique_participants = db.scalar(
            select(func.count(distinct(EventParticipant.participant_id))).where(_safe_in(EventParticipant.event_id, ids))
        ) or 0
        awards_count = db.scalar(select(func.count(CompetitionResult.id)).where(_safe_in(CompetitionResult.event_id, ids))) or 0
        rows.append(
            {
                "department": department.code,
                "department_name": department.name,
                "event_count": event_count,
                "participation_count": participation_count,
                "unique_participants": unique_participants,
                "awards_count": awards_count,
            }
        )

    max_events = max((row["event_count"] for row in rows), default=0) or 1
    max_unique = max((row["unique_participants"] for row in rows), default=0) or 1
    max_awards = max((row["awards_count"] for row in rows), default=0) or 1
    for row in rows:
        row["engagement_score"] = round(
            40 * (row["event_count"] / max_events)
            + 40 * (row["unique_participants"] / max_unique)
            + 20 * (row["awards_count"] / max_awards),
            2,
        )
    return sorted(rows, key=lambda item: item["engagement_score"], reverse=True)
