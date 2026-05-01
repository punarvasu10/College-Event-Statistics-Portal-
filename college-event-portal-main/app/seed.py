from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .models import CompetitionResult, Department, Event, EventCategory, EventParticipant, Participant, User
from .security import hash_password
from .utils import normalize_name, normalize_roll, semester_from_date, slugify


DEPARTMENTS = [
    ("CSE", "Computer Science and Engineering"),
    ("ISE", "Information Science and Engineering"),
    ("ECE", "Electronics and Communication Engineering"),
    ("ME", "Mechanical Engineering"),
    ("CIV", "Civil Engineering"),
    ("MBA", "Master of Business Administration"),
    ("SAHSS", "School of Arts, Humanities & Social Sciences"),
    ("SMS", "School of Management Sciences"),
    ("SLGPP", "School of Law, Governance & Public Policy"),
    ("SMNS", "School of Mathematics & Natural Sciences"),
    ("SBS", "School of Biosciences"),
    ("SOE", "School of Engineering"),
]

CATEGORIES = [
    ("Technical", True),
    ("Cultural", True),
    ("Sports", True),
    ("Workshop", False),
    ("Literary", True),
    ("Fine Arts", True),
    ("Performing Arts", True),
    ("Other", False),
]


def bootstrap_admin(db: Session, settings: Settings) -> User:
    email = settings.bootstrap_admin_email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if user:
        return user
    user = User(
        email=email,
        name=settings.bootstrap_admin_name,
        role="admin",
        password_hash=hash_password(settings.bootstrap_admin_password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def seed_reference_data(db: Session) -> None:
    for code, name in DEPARTMENTS:
        department = db.scalar(select(Department).where(Department.code == code))
        if not department:
            db.add(Department(code=code, name=name))
        elif department.name != name:
            department.name = name
    for name, competitive in CATEGORIES:
        category = db.scalar(select(EventCategory).where(EventCategory.slug == slugify(name)))
        if not category:
            db.add(EventCategory(name=name, slug=slugify(name), is_competitive_default=competitive))
        else:
            category.name = name
            category.is_competitive_default = competitive
    db.commit()


def _department(db: Session, code: str) -> Department:
    return db.scalar(select(Department).where(Department.code == code))


def _category(db: Session, name: str) -> EventCategory:
    return db.scalar(select(EventCategory).where(EventCategory.slug == slugify(name)))


def seed_sample_data(db: Session, admin_user: User | None = None) -> None:
    seed_reference_data(db)
    if db.scalar(select(Event.id).limit(1)):
        return

    sample_events = [
        ("Samyuthi Technical Fest", "CSE", "Technical", date(2026, 2, 12), "Main Auditorium", True, "Dr. Rao"),
        ("Ojas Cultural Evening", "MBA", "Cultural", date(2026, 3, 8), "Open Air Theatre", True, "Prof. Meera"),
        ("AI for Engineers Workshop", "CSE", "Workshop", date(2026, 1, 20), "Lab Block 3", False, "Ms. Kavya"),
        ("Inter Department Cricket", "ME", "Sports", date(2025, 11, 17), "College Ground", True, "Mr. Santhosh"),
        ("Cyber Security Quiz", "ISE", "Technical", date(2025, 10, 5), "Seminar Hall", True, "Dr. Nithin"),
        ("Robotics Demonstration", "ECE", "Technical", date(2025, 9, 11), "ECE Lab", False, "Prof. Asha"),
        ("Green Campus Awareness", "CIV", "Other", date(2025, 8, 28), "Civil Seminar Hall", False, "Dr. Manjunath"),
        ("Startup Pitch Challenge", "MBA", "Technical", date(2026, 4, 15), "Incubation Centre", True, "Prof. Harish"),
    ]

    events: list[Event] = []
    for name, dept_code, category_name, event_date, venue, is_competition, organizer in sample_events:
        event = Event(
            name=name,
            department=_department(db, dept_code),
            category=_category(db, category_name),
            event_date=event_date,
            semester=semester_from_date(event_date),
            venue=venue,
            description=f"Sample data for {name}.",
            organizer_name=organizer,
            is_competition=is_competition,
            expected_audience=120,
            created_by_id=admin_user.id if admin_user else None,
            source_system="sample",
            source_file="seed_sample_data",
            external_reference=f"sample::{dept_code}::{slugify(name)}",
        )
        db.add(event)
        events.append(event)
    db.flush()

    sample_participants = [
        ("Ananya Sharma", "CSE001", "CSE", 3),
        ("Rahul Kumar", "CSE002", "CSE", 2),
        ("Neha R", "ISE011", "ISE", 3),
        ("Karthik S", "ECE021", "ECE", 2),
        ("Priya N", "MBA031", "MBA", 1),
        ("Vikram P", "ME041", "ME", 4),
        ("Divya M", "CIV051", "CIV", 2),
        ("Sana Ali", "CSE003", "CSE", 1),
        ("Arjun Gowda", "ISE012", "ISE", 4),
        ("Megha Iyer", "ECE022", "ECE", 3),
    ]

    participants: list[Participant] = []
    for name, roll, dept_code, year in sample_participants:
        roll_value = normalize_roll(roll)
        participant = Participant(
            participant_type="internal",
            name=normalize_name(name),
            roll_number=roll_value,
            department=_department(db, dept_code),
            year_of_study=year,
            source_system="sample",
            source_identifier=f"sample:{roll_value}",
        )
        db.add(participant)
        participants.append(participant)

    external = Participant(
        participant_type="external",
        name="Rohan External",
        external_institution="Partner College",
        email="rohan@example.edu",
        source_system="sample",
        source_identifier="sample:external:rohan@example.edu",
    )
    db.add(external)
    participants.append(external)
    db.flush()

    links: list[EventParticipant] = []
    assignment_map = {
        0: [0, 1, 2, 3, 7, 10],
        1: [4, 5, 6, 8, 9],
        2: [0, 2, 3, 4, 7, 8],
        3: [1, 5, 6, 8],
        4: [0, 1, 2, 8, 10],
        5: [3, 9, 10],
        6: [6, 7, 9],
        7: [1, 4, 7, 8, 10],
    }
    for event_index, participant_indexes in assignment_map.items():
        for participant_index in participant_indexes:
            link = EventParticipant(
                event=events[event_index], participant=participants[participant_index], source_system="sample"
            )
            db.add(link)
            links.append(link)
    db.flush()

    def add_result(event: Event, participant: Participant, rank: int, award: str) -> None:
        link = next(item for item in links if item.event_id == event.id and item.participant_id == participant.id)
        db.add(CompetitionResult(event=event, event_participant=link, rank_position=rank, award_prize=award))

    add_result(events[0], participants[0], 1, "Gold Medal")
    add_result(events[0], participants[2], 2, "Silver Medal")
    add_result(events[1], participants[4], 1, "Best Performance")
    add_result(events[3], participants[5], 1, "Winner")
    add_result(events[4], participants[8], 1, "First Prize")
    add_result(events[7], participants[4], 1, "Best Pitch")
    add_result(events[7], participants[7], 2, "Runner Up")
    db.commit()
