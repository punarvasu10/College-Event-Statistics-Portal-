import argparse

from .config import get_settings
from .database import SessionLocal, init_db
from .importers.university_excel import import_university_excel_file
from .processing.run import run_processing
from .seed import bootstrap_admin, seed_reference_data, seed_sample_data


def main() -> None:
    parser = argparse.ArgumentParser(description="College Event Portal management CLI")
    parser.add_argument(
        "command",
        choices=["init-db", "seed", "process", "import-university-excel"],
        help="Command to run",
    )
    parser.add_argument("path", nargs="?", help="Excel path for import-university-excel")
    args = parser.parse_args()

    settings = get_settings()
    if args.command == "init-db":
        init_db()
        print("Database tables created or already present.")
        return

    if args.command == "seed":
        init_db()
        with SessionLocal() as db:
            admin = bootstrap_admin(db, settings)
            seed_reference_data(db)
            seed_sample_data(db, admin)
        print("Reference data, sample data and bootstrap admin are ready.")
        return

    if args.command == "process":
        run_processing()
        return

    if args.command == "import-university-excel":
        init_db()
        path = args.path or settings.university_excel_path
        with SessionLocal() as db:
            bootstrap_admin(db, settings)
            seed_reference_data(db)
            summary = import_university_excel_file(
                db,
                path,
                default_event_date=settings.ojas_default_event_date,
                default_venue=settings.ojas_default_venue,
            )
        print(summary.message)
        print(
            f"Rows seen: {summary.rows_seen}; imported: {summary.rows_imported}; skipped: {summary.rows_skipped}; "
            f"events touched: {summary.events_created_or_updated}; participants touched: {summary.participants_created_or_updated}."
        )
        return


if __name__ == "__main__":
    main()
