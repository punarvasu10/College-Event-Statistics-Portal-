from datetime import date

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..dependencies import get_current_user
from ..models import CompetitionResult, Department, Event, EventCategory, EventParticipant, Participant, User
from ..security import flash, get_csrf_token, pop_flashes, verify_csrf_token, verify_password
from ..services.analytics_service import AnalyticsFilters, get_dashboard_data
from ..utils import normalize_name, normalize_roll, semester_from_date

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def render(request: Request, db: Session, template_name: str, **context):  # noqa: ANN201
    context.update(
        {
            "request": request,
            "settings": get_settings(),
            "current_user": get_current_user(request, db),
            "csrf_token": get_csrf_token(request),
            "flashes": pop_flashes(request),
        }
    )
    return templates.TemplateResponse(template_name, context)


def _login_redirect() -> RedirectResponse:
    return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)


def _require_user(request: Request, db: Session) -> User | RedirectResponse:
    user = get_current_user(request, db)
    if not user:
        flash(request, "Please log in to continue.", "warning")
        return _login_redirect()
    return user


@router.get("/")
def home() -> RedirectResponse:
    return RedirectResponse(url="/dashboard", status_code=status.HTTP_307_TEMPORARY_REDIRECT)


@router.get("/login")
def login_form(request: Request, db: Session = Depends(get_db)):
    return render(request, db, "login.html")


@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    verify_csrf_token(request, csrf_token)
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        flash(request, "Invalid email or password.", "danger")
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    request.session["user_id"] = user.id
    flash(request, f"Welcome, {user.name}.", "success")
    return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout")
def logout(request: Request, csrf_token: str = Form(...)) -> RedirectResponse:
    verify_csrf_token(request, csrf_token)
    request.session.pop("user_id", None)
    flash(request, "You have been logged out.", "info")
    return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/dashboard")
def dashboard(
    request: Request,
    department_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
):
    filters = AnalyticsFilters(department_id=department_id, category_id=category_id, start_date=start_date, end_date=end_date)
    data = get_dashboard_data(db, filters)
    return render(
        request,
        db,
        "dashboard.html",
        departments=db.execute(select(Department).order_by(Department.code)).scalars().all(),
        categories=db.execute(select(EventCategory).order_by(EventCategory.name)).scalars().all(),
        data=data,
        filters={
            "department_id": department_id or "",
            "category_id": category_id or "",
            "start_date": start_date.isoformat() if start_date else "",
            "end_date": end_date.isoformat() if end_date else "",
        },
    )


@router.get("/events")
def events_list(
    request: Request,
    department_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Event).order_by(Event.event_date.desc(), Event.name)
    if department_id:
        stmt = stmt.where(Event.department_id == department_id)
    if category_id:
        stmt = stmt.where(Event.category_id == category_id)
    if start_date:
        stmt = stmt.where(Event.event_date >= start_date)
    if end_date:
        stmt = stmt.where(Event.event_date <= end_date)
    events = db.execute(stmt).scalars().all()
    return render(
        request,
        db,
        "events/list.html",
        events=events,
        departments=db.execute(select(Department).order_by(Department.code)).scalars().all(),
        categories=db.execute(select(EventCategory).order_by(EventCategory.name)).scalars().all(),
        filters={
            "department_id": department_id or "",
            "category_id": category_id or "",
            "start_date": start_date.isoformat() if start_date else "",
            "end_date": end_date.isoformat() if end_date else "",
        },
    )


@router.get("/events/new")
def event_new_form(request: Request, db: Session = Depends(get_db)):
    user = _require_user(request, db)
    if isinstance(user, RedirectResponse):
        return user
    return render(
        request,
        db,
        "events/new.html",
        departments=db.execute(select(Department).order_by(Department.code)).scalars().all(),
        categories=db.execute(select(EventCategory).order_by(EventCategory.name)).scalars().all(),
    )


@router.post("/events/new")
def event_new_submit(
    request: Request,
    name: str = Form(...),
    department_id: int = Form(...),
    category_id: int = Form(...),
    event_date: date = Form(...),
    venue: str = Form(...),
    description: str = Form(""),
    organizer_name: str = Form(...),
    is_competition: bool = Form(False),
    expected_audience: str = Form(""),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    verify_csrf_token(request, csrf_token)
    user = _require_user(request, db)
    if isinstance(user, RedirectResponse):
        return user
    event = Event(
        name=normalize_name(name),
        department_id=department_id,
        category_id=category_id,
        event_date=event_date,
        semester=semester_from_date(event_date),
        venue=venue.strip(),
        description=description.strip() or None,
        organizer_name=normalize_name(organizer_name),
        is_competition=is_competition,
        expected_audience=int(expected_audience) if expected_audience.strip().isdigit() else None,
        created_by_id=user.id,
        source_system="manual",
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    flash(request, "Event created successfully.", "success")
    return RedirectResponse(url=f"/events/{event.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/events/{event_id}")
def event_detail(event_id: int, request: Request, db: Session = Depends(get_db)):
    event = db.get(Event, event_id)
    if not event:
        flash(request, "Event not found.", "warning")
        return RedirectResponse(url="/events", status_code=status.HTTP_303_SEE_OTHER)
    participants = db.execute(
        select(EventParticipant).where(EventParticipant.event_id == event.id).order_by(EventParticipant.created_at)
    ).scalars().all()
    results = db.execute(
        select(CompetitionResult).where(CompetitionResult.event_id == event.id).order_by(CompetitionResult.rank_position)
    ).scalars().all()
    return render(request, db, "events/detail.html", event=event, participants=participants, results=results)


@router.get("/events/{event_id}/participants/new")
def participant_new_form(event_id: int, request: Request, db: Session = Depends(get_db)):
    user = _require_user(request, db)
    if isinstance(user, RedirectResponse):
        return user
    event = db.get(Event, event_id)
    if not event:
        flash(request, "Event not found.", "warning")
        return RedirectResponse(url="/events", status_code=status.HTTP_303_SEE_OTHER)
    return render(
        request,
        db,
        "events/participant_form.html",
        event=event,
        departments=db.execute(select(Department).order_by(Department.code)).scalars().all(),
    )


@router.post("/events/{event_id}/participants/new")
def participant_new_submit(
    event_id: int,
    request: Request,
    participant_type: str = Form(...),
    name: str = Form(...),
    roll_number: str = Form(""),
    department_id: str = Form(""),
    year_of_study: str = Form(""),
    external_institution: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    team_name: str = Form(""),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    verify_csrf_token(request, csrf_token)
    user = _require_user(request, db)
    if isinstance(user, RedirectResponse):
        return user
    event = db.get(Event, event_id)
    if not event:
        flash(request, "Event not found.", "warning")
        return RedirectResponse(url="/events", status_code=status.HTTP_303_SEE_OTHER)

    participant_type = participant_type.strip().lower()
    roll = normalize_roll(roll_number)
    if participant_type == "internal" and not roll:
        flash(request, "Roll number is required for internal participants.", "danger")
        return RedirectResponse(url=f"/events/{event.id}/participants/new", status_code=status.HTTP_303_SEE_OTHER)

    participant = None
    if roll:
        participant = db.scalar(select(Participant).where(Participant.roll_number == roll))
    if not participant:
        participant = Participant(
            participant_type=participant_type,
            name=normalize_name(name),
            roll_number=roll,
            department_id=int(department_id) if department_id else None,
            year_of_study=int(year_of_study) if year_of_study.isdigit() else None,
            external_institution=external_institution.strip() or None,
            email=email.lower().strip() or None,
            phone=phone.strip() or None,
            source_system="manual",
            source_identifier=f"manual:{roll}" if roll else None,
        )
        db.add(participant)
        db.flush()
    else:
        participant.name = normalize_name(name) or participant.name
        if department_id:
            participant.department_id = int(department_id)
        if year_of_study.isdigit():
            participant.year_of_study = int(year_of_study)
        if email.strip():
            participant.email = email.lower().strip()
        if phone.strip():
            participant.phone = phone.strip()

    link = EventParticipant(
        event_id=event.id,
        participant_id=participant.id,
        attendance_status="registered",
        team_name=team_name.strip() or None,
        source_system="manual",
    )
    db.add(link)
    try:
        db.commit()
        flash(request, "Participant added successfully.", "success")
    except IntegrityError:
        db.rollback()
        flash(request, "This participant is already registered for the event.", "warning")
    return RedirectResponse(url=f"/events/{event.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/events/{event_id}/results/new")
def result_new_form(event_id: int, request: Request, db: Session = Depends(get_db)):
    user = _require_user(request, db)
    if isinstance(user, RedirectResponse):
        return user
    event = db.get(Event, event_id)
    if not event:
        flash(request, "Event not found.", "warning")
        return RedirectResponse(url="/events", status_code=status.HTTP_303_SEE_OTHER)
    if not event.is_competition:
        flash(request, "Results can be added only to competition events.", "warning")
        return RedirectResponse(url=f"/events/{event.id}", status_code=status.HTTP_303_SEE_OTHER)
    participant_links = db.execute(
        select(EventParticipant).where(EventParticipant.event_id == event.id).order_by(EventParticipant.created_at)
    ).scalars().all()
    return render(request, db, "events/result_form.html", event=event, participant_links=participant_links)


@router.post("/events/{event_id}/results/new")
def result_new_submit(
    event_id: int,
    request: Request,
    event_participant_id: int = Form(...),
    rank_position: int = Form(...),
    award_prize: str = Form(""),
    remarks: str = Form(""),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    verify_csrf_token(request, csrf_token)
    user = _require_user(request, db)
    if isinstance(user, RedirectResponse):
        return user
    event = db.get(Event, event_id)
    link = db.get(EventParticipant, event_participant_id)
    if not event or not link or link.event_id != event.id:
        flash(request, "Invalid result request.", "danger")
        return RedirectResponse(url="/events", status_code=status.HTTP_303_SEE_OTHER)
    result = CompetitionResult(
        event_id=event.id,
        event_participant_id=link.id,
        rank_position=rank_position,
        award_prize=award_prize.strip() or None,
        remarks=remarks.strip() or None,
    )
    db.add(result)
    try:
        db.commit()
        flash(request, "Competition result saved.", "success")
    except IntegrityError:
        db.rollback()
        flash(request, "A result already exists for this participant.", "warning")
    return RedirectResponse(url=f"/events/{event.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/students")
def student_lookup(
    request: Request,
    q: str = Query(default=""),
    roll_number: str = Query(default=""),
    db: Session = Depends(get_db),
):
    search_term = (q or roll_number or "").strip()
    participants: list[Participant] = []
    histories: dict[int, list[EventParticipant]] = {}
    if search_term:
        normalized_roll = normalize_roll(search_term)
        like_value = f"%{search_term.lower()}%"
        conditions = [
            func.lower(Participant.name).like(like_value),
            func.lower(Participant.email).like(like_value),
            func.lower(Participant.source_identifier).like(like_value),
        ]
        if normalized_roll:
            conditions.append(Participant.roll_number == normalized_roll)
        participants = db.execute(
            select(Participant)
            .where(or_(*conditions))
            .order_by(Participant.name)
            .limit(25)
        ).scalars().all()
        for participant in participants:
            histories[participant.id] = db.execute(
                select(EventParticipant)
                .where(EventParticipant.participant_id == participant.id)
                .order_by(EventParticipant.created_at.desc())
            ).scalars().all()
        if not participants:
            flash(request, "No student found for that search value.", "warning")
    return render(
        request,
        db,
        "students.html",
        participants=participants,
        histories=histories,
        search_term=search_term,
    )
