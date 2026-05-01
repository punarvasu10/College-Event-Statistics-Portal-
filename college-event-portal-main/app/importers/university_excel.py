from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import zipfile
import xml.etree.ElementTree as ET

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import DataImport, Department, Event, EventCategory, EventParticipant, Participant, RawImportRecord
from ..processing.run import clean_and_recompute
from ..utils import normalize_name, normalize_roll, semester_from_date, slugify

SOURCE_NAME = "OJAS_2K26_UNIVERSITY_EXCEL"
XLSX_NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
SCHOOL_CODE_MAP = {
    "school of arts, humanities & social sciences": "SAHSS",
    "school of management sciences": "SMS",
    "school of law, governance & public policy": "SLGPP",
    "school of mathematics & natural sciences": "SMNS",
    "school of biosciences": "SBS",
    "school of engineering": "SOE",
}


@dataclass(frozen=True)
class UniversityExcelRow:
    source_row_number: int
    hosting_school: str
    event_name: str
    student_name: str
    university_identifier: str | None
    contact_number: str | None
    participant_school: str | None


@dataclass(frozen=True)
class ImportSummary:
    source_name: str
    file_name: str
    rows_seen: int
    rows_imported: int
    rows_skipped: int
    events_created_or_updated: int
    participants_created_or_updated: int
    message: str


def import_university_excel_file(
    db: Session,
    file_path: str | Path,
    *,
    default_event_date: date,
    default_venue: str,
    source_name: str = SOURCE_NAME,
) -> ImportSummary:
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"University Excel file not found: {path}")

    file_hash = _sha256(path)
    rows = parse_university_excel(path)
    data_import = db.scalar(select(DataImport).where(DataImport.file_hash == file_hash))
    if not data_import:
        data_import = DataImport(
            source_name=source_name,
            source_file_name=path.name,
            file_hash=file_hash,
            status="running",
        )
        db.add(data_import)
        db.flush()
    else:
        data_import.source_name = source_name
        data_import.source_file_name = path.name
        data_import.started_at = datetime.now(timezone.utc)
        data_import.finished_at = None
        data_import.status = "running"
        data_import.rows_seen = 0
        data_import.rows_imported = 0
        data_import.rows_skipped = 0
        data_import.message = None
        db.flush()

    event_ids_touched: set[int] = set()
    participant_ids_touched: set[int] = set()
    rows_imported = 0
    rows_skipped = 0

    try:
        for row in rows:
            raw_record = _upsert_raw_record(db, data_import, row)
            if not row.student_name or not row.event_name or not row.hosting_school:
                raw_record.validation_status = "skipped"
                raw_record.validation_message = "Missing event, hosting school, or student name."
                rows_skipped += 1
                continue

            hosting_department = _ensure_department(db, row.hosting_school)
            participant_department = _ensure_department(db, row.participant_school or row.hosting_school)
            category = _ensure_category(db, _infer_category(row.event_name))
            event = _ensure_event(
                db,
                row,
                hosting_department,
                category,
                path.name,
                default_event_date,
                default_venue,
                source_name,
            )
            participant = _ensure_participant(db, row, participant_department, source_name)
            link = _ensure_event_participant(db, event, participant, row, source_name)
            raw_record.validation_status = "accepted"
            raw_record.validation_message = _validation_message(row)
            event_ids_touched.add(event.id)
            participant_ids_touched.add(participant.id)
            if link.id:
                rows_imported += 1

        db.flush()
        for event_id in event_ids_touched:
            count = db.scalar(select(func.count(EventParticipant.id)).where(EventParticipant.event_id == event_id)) or 0
            event = db.get(Event, event_id)
            if event:
                event.expected_audience = count
        clean_and_recompute(db)
        data_import.rows_seen = len(rows)
        data_import.rows_imported = rows_imported
        data_import.rows_skipped = rows_skipped
        data_import.status = "success"
        data_import.finished_at = datetime.now(timezone.utc)
        data_import.message = (
            f"Imported {rows_imported} OJAS 2K26 participation rows into normalized event, "
            f"participant and registration tables."
        )
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        data_import = db.scalar(select(DataImport).where(DataImport.file_hash == file_hash))
        if data_import:
            data_import.status = "failed"
            data_import.finished_at = datetime.now(timezone.utc)
            data_import.message = str(exc)
            db.commit()
        raise

    return ImportSummary(
        source_name=source_name,
        file_name=path.name,
        rows_seen=len(rows),
        rows_imported=rows_imported,
        rows_skipped=rows_skipped,
        events_created_or_updated=len(event_ids_touched),
        participants_created_or_updated=len(participant_ids_touched),
        message=data_import.message or "Import completed.",
    )


def parse_university_excel(file_path: str | Path) -> list[UniversityExcelRow]:
    sheet_rows = _read_first_sheet(Path(file_path))
    parsed: list[UniversityExcelRow] = []
    current_school: str | None = None
    current_event: str | None = None

    for source_row_number, values in sheet_rows[1:]:
        a = _cell(values, 0)
        name = _cell(values, 1)
        identifier = _cell(values, 2)
        contact = _cell(values, 3)
        participant_school = _cell(values, 4)

        if a and not any([name, identifier, contact, participant_school]):
            if a.lower().startswith("school of"):
                current_school = _normalize_whitespace(a)
                current_event = None
            elif re.match(r"^\d+[.)]\s*", a):
                current_event = re.sub(r"^\d+[.)]\s*", "", a).strip()
            continue

        if name or identifier or contact or participant_school:
            parsed.append(
                UniversityExcelRow(
                    source_row_number=source_row_number,
                    hosting_school=current_school or "Unknown School",
                    event_name=current_event or "Unknown Event",
                    student_name=_normalize_whitespace(name),
                    university_identifier=_normalize_whitespace(identifier) or None,
                    contact_number=_normalize_phone(contact),
                    participant_school=_normalize_whitespace(participant_school) or None,
                )
            )

    return parsed


def _read_first_sheet(path: Path) -> list[tuple[int, list[str]]]:
    with zipfile.ZipFile(path) as archive:
        shared_strings = _shared_strings(archive)
        sheet_name = _first_sheet_name(archive)
        sheet = ET.fromstring(archive.read(sheet_name))
        rows: list[tuple[int, list[str]]] = []
        for row in sheet.findall(".//x:sheetData/x:row", XLSX_NS):
            row_number = int(row.attrib["r"])
            cells: dict[int, str] = {}
            for cell in row.findall("x:c", XLSX_NS):
                column_number = _column_number(cell.attrib.get("r", "A1"))
                cells[column_number] = _cell_value(cell, shared_strings)
            max_column = max(cells.keys(), default=0)
            rows.append((row_number, [cells.get(i, "") for i in range(1, max_column + 1)]))
        return rows


def _first_sheet_name(archive: zipfile.ZipFile) -> str:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    first_sheet = workbook.find(".//x:sheets/x:sheet", XLSX_NS)
    if first_sheet is None:
        raise ValueError("Workbook does not contain a worksheet.")
    rel_id = first_sheet.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
    relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    for rel in relationships:
        if rel.attrib.get("Id") == rel_id:
            target = rel.attrib["Target"]
            if target.startswith("/xl/"):
                return target.lstrip("/")
            if target.startswith("/"):
                return "xl/" + target.lstrip("/")
            return "xl/" + target
    return "xl/worksheets/sheet1.xml"


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    values = []
    for item in root.findall("x:si", XLSX_NS):
        values.append("".join(text.text or "" for text in item.findall(".//x:t", XLSX_NS)))
    return values


def _cell_value(cell: ET.Element, shared_strings: list[str]) -> str:
    cell_type = cell.attrib.get("t")
    value_element = cell.find("x:v", XLSX_NS)
    if cell_type == "inlineStr":
        inline = cell.find("x:is", XLSX_NS)
        if inline is None:
            return ""
        return _normalize_whitespace("".join(text.text or "" for text in inline.findall(".//x:t", XLSX_NS)))
    if value_element is None or value_element.text is None:
        return ""
    raw_value = value_element.text
    if cell_type == "s":
        return _normalize_whitespace(shared_strings[int(raw_value)])
    return _normalize_whitespace(raw_value)


def _column_number(cell_reference: str) -> int:
    letters = re.sub(r"[^A-Z]", "", cell_reference.upper())
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number


def _cell(values: list[str], index: int) -> str:
    if index >= len(values):
        return ""
    return _normalize_whitespace(values[index])


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_whitespace(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.replace("\r", " ").replace("\n", " ").split())


def _normalize_phone(value: str | None) -> str | None:
    digits = re.sub(r"\D+", "", value or "")
    return digits or None


def _school_code(name: str | None) -> str:
    cleaned = _normalize_whitespace(name).lower()
    if cleaned in SCHOOL_CODE_MAP:
        return SCHOOL_CODE_MAP[cleaned]
    important_words = [word for word in re.findall(r"[A-Za-z]+", cleaned) if word not in {"school", "of", "and", "the"}]
    code = "".join(word[0] for word in important_words[:5]).upper()
    return (code or "SCH")[:20]


def _ensure_department(db: Session, department_name: str) -> Department:
    name = _normalize_whitespace(department_name) or "Unknown School"
    code = _school_code(name)
    department = db.scalar(select(Department).where(Department.code == code))
    if department:
        if department.name != name:
            department.name = name
        return department
    department = db.scalar(select(Department).where(Department.name == name))
    if department:
        department.code = code
        return department
    department = Department(code=code, name=name)
    db.add(department)
    db.flush()
    return department


def _ensure_category(db: Session, category_name: str) -> EventCategory:
    slug = slugify(category_name)
    category = db.scalar(select(EventCategory).where(EventCategory.slug == slug))
    if category:
        return category
    category = EventCategory(name=category_name, slug=slug, is_competitive_default=True)
    db.add(category)
    db.flush()
    return category


def _ensure_event(
    db: Session,
    row: UniversityExcelRow,
    department: Department,
    category: EventCategory,
    source_file: str,
    default_event_date: date,
    default_venue: str,
    source_name: str,
) -> Event:
    external_reference = f"{source_name}:{_school_code(row.hosting_school)}:{slugify(row.event_name)}"
    event = db.scalar(select(Event).where(Event.external_reference == external_reference))
    event_name = f"OJAS 2K26 - {row.event_name}"
    if not event:
        event = db.scalar(select(Event).where(Event.name == event_name, Event.department_id == department.id))
    if not event:
        event = Event(
            name=event_name,
            department_id=department.id,
            category_id=category.id,
            event_date=default_event_date,
            semester=semester_from_date(default_event_date),
            venue=default_venue,
            description=f"Imported from university-provided OJAS 2K26 student registration Excel. Hosting school: {row.hosting_school}.",
            organizer_name=row.hosting_school,
            is_competition=True,
            expected_audience=None,
            source_system=source_name,
            source_file=source_file,
            external_reference=external_reference,
        )
        db.add(event)
        db.flush()
    else:
        event.department_id = department.id
        event.category_id = category.id
        event.event_date = default_event_date
        event.semester = semester_from_date(default_event_date)
        event.venue = event.venue or default_venue
        event.organizer_name = row.hosting_school
        event.is_competition = True
        event.source_system = source_name
        event.source_file = source_file
        event.external_reference = external_reference
    return event


def _ensure_participant(db: Session, row: UniversityExcelRow, department: Department, source_name: str) -> Participant:
    email = _email_or_none(row.university_identifier)
    roll_number = _roll_or_none(row.university_identifier) if not email else None
    source_identifier = _source_identifier(row, email, roll_number, source_name)
    participant = None
    if roll_number:
        participant = db.scalar(select(Participant).where(Participant.roll_number == roll_number))
    if not participant and source_identifier:
        participant = db.scalar(select(Participant).where(Participant.source_identifier == source_identifier))
    if not participant and email:
        participant = db.scalar(select(Participant).where(func.lower(Participant.email) == email.lower()))
    if not participant:
        participant = Participant(
            participant_type="internal",
            name=normalize_name(row.student_name),
            roll_number=roll_number,
            department_id=department.id,
            email=email,
            phone=row.contact_number,
            source_system=source_name,
            source_identifier=source_identifier,
        )
        db.add(participant)
        db.flush()
    else:
        participant.participant_type = "internal"
        participant.name = normalize_name(row.student_name) or participant.name
        participant.department_id = department.id
        participant.email = email or participant.email
        participant.phone = row.contact_number or participant.phone
        participant.source_system = participant.source_system or source_name
        participant.source_identifier = participant.source_identifier or source_identifier
    return participant


def _ensure_event_participant(
    db: Session, event: Event, participant: Participant, row: UniversityExcelRow, source_name: str
) -> EventParticipant:
    link = db.scalar(
        select(EventParticipant).where(EventParticipant.event_id == event.id, EventParticipant.participant_id == participant.id)
    )
    if not link:
        link = EventParticipant(
            event_id=event.id,
            participant_id=participant.id,
            attendance_status="registered",
            team_name=_team_name(row),
            source_system=source_name,
            source_row_number=row.source_row_number,
        )
        db.add(link)
        db.flush()
    else:
        link.attendance_status = link.attendance_status or "registered"
        link.team_name = link.team_name or _team_name(row)
        link.source_system = link.source_system or source_name
        link.source_row_number = link.source_row_number or row.source_row_number
    return link


def _upsert_raw_record(db: Session, data_import: DataImport, row: UniversityExcelRow) -> RawImportRecord:
    record = db.scalar(
        select(RawImportRecord).where(
            RawImportRecord.data_import_id == data_import.id,
            RawImportRecord.source_row_number == row.source_row_number,
        )
    )
    payload = json.dumps(row.__dict__, ensure_ascii=False)
    if not record:
        record = RawImportRecord(data_import_id=data_import.id, source_row_number=row.source_row_number)
        db.add(record)
    record.hosting_department_name = row.hosting_school
    record.event_name = row.event_name
    record.participant_name = row.student_name
    record.university_identifier = row.university_identifier
    record.contact_number = row.contact_number
    record.participant_department_name = row.participant_school
    record.raw_payload = payload
    return record


def _email_or_none(value: str | None) -> str | None:
    if not value:
        return None
    candidate = value.strip().lower().replace(" ", "").replace("\n", "")
    candidate = candidate.replace("edu,in", "edu.in")
    candidate = candidate.replace(",", ".")
    if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", candidate):
        return candidate
    return None


def _roll_or_none(value: str | None) -> str | None:
    candidate = normalize_roll(value)
    if not candidate:
        return None
    if re.fullmatch(r"\d{2}(UG|PG)\d{3,6}", candidate):
        return candidate
    if re.fullmatch(r"CU\d{2}[A-Z]{2,6}\d{2,5}[A-Z]?", candidate):
        return candidate
    return None


def _source_identifier(row: UniversityExcelRow, email: str | None, roll_number: str | None, source_name: str) -> str:
    if email:
        return f"{source_name}:email:{email}"
    if roll_number:
        return f"{source_name}:roll:{roll_number}"
    identity = "|".join(
        [
            normalize_name(row.student_name).lower(),
            row.contact_number or "",
            _normalize_whitespace(row.participant_school or row.hosting_school).lower(),
        ]
    )
    digest = hashlib.sha1(identity.encode("utf-8")).hexdigest()[:16]
    return f"{source_name}:generated:{digest}"


def _validation_message(row: UniversityExcelRow) -> str | None:
    if row.university_identifier and not _email_or_none(row.university_identifier) and not _roll_or_none(row.university_identifier):
        return "University mail ID value was kept in raw import records because it is not a valid email or recognizable roll number."
    return None


def _team_name(row: UniversityExcelRow) -> str | None:
    name = row.student_name or ""
    if "," in name or " and " in name.lower() or " & " in name:
        return name[:120]
    return None


def _infer_category(event_name: str) -> str:
    value = event_name.lower()
    if any(keyword in value for keyword in ["website", "app development", "coding", "hackathon"]):
        return "Technical"
    if any(keyword in value for keyword in ["e-sport", "esport", "sport"]):
        return "Sports"
    if any(keyword in value for keyword in ["debate", "essay", "speech", "elocution", "poetry", "quiz"]):
        return "Literary"
    if any(keyword in value for keyword in ["poster", "painting", "photography", "reel", "movie"]):
        return "Fine Arts"
    if any(keyword in value for keyword in ["vocal", "dance", "song", "acting", "skit", "instrumental", "chanting", "folk"]):
        return "Performing Arts"
    return "Cultural"
