import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.levels import PASS_THRESHOLD
from app.db import Base, SessionLocal, engine
from app.models import Case, Level

DEFAULT_LEVELS = [
    {
        "number": 1,
        "title": "Foundation",
        "pass_threshold": PASS_THRESHOLD,
        "certificate_threshold": None,
    },
    {
        "number": 2,
        "title": "Developing Advocate",
        "pass_threshold": PASS_THRESHOLD,
        "certificate_threshold": None,
    },
    {
        "number": 3,
        "title": "Practicing Advocate",
        "pass_threshold": PASS_THRESHOLD,
        "certificate_threshold": None,
    },
    {
        "number": 4,
        "title": "Advanced Advocate",
        "pass_threshold": PASS_THRESHOLD,
        "certificate_threshold": None,
    },
    {
        "number": 5,
        "title": "Courtroom Proficiency",
        "pass_threshold": PASS_THRESHOLD,
        "certificate_threshold": None,
    },
]


def seed(db: Session | None = None) -> dict[str, int]:
    """
    Inserts missing levels 1 to 5 and case files into the database.
    Existing levels, cases, student records, and progress rows are never changed.
    Safe to execute multiple times (idempotent and insert-only).
    """
    should_close = False
    if db is None:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        should_close = True
    else:
        Base.metadata.create_all(bind=db.get_bind())

    stats = {
        "created_level_rows": 0,
        "preserved_level_rows": 0,
        "created_case_rows": 0,
        "preserved_case_rows": 0,
    }

    try:
        # 1. Insert missing levels without normalizing or overwriting existing rows.
        for lvl_info in DEFAULT_LEVELS:
            existing_lvl = db.query(Level).filter(Level.number == lvl_info["number"]).first()
            if existing_lvl:
                stats["preserved_level_rows"] += 1
            else:
                db.add(
                    Level(
                        number=lvl_info["number"],
                        title=lvl_info["title"],
                        pass_threshold=lvl_info["pass_threshold"],
                        certificate_threshold=lvl_info["certificate_threshold"],
                    )
                )
                stats["created_level_rows"] += 1

        # 2. Insert missing cases; existing case dossiers remain untouched.
        cases_dir = Path(__file__).resolve().parent / "data" / "cases"
        if cases_dir.exists():
            for json_file in cases_dir.glob("*.json"):
                with open(json_file, "r", encoding="utf-8") as f:
                    case_data = json.load(f)

                slug = case_data.get("slug") or json_file.stem
                title = case_data.get("title", slug.replace("_", " ").title())
                jurisdiction = case_data.get("jurisdiction", "Demo jurisdiction")
                domain_slug = case_data.get("domain_slug", "contract")
                level_number = case_data.get("level_number", 1)
                case_json_str = json.dumps(case_data)

                existing_case = db.query(Case).filter(Case.slug == slug).first()
                if existing_case:
                    stats["preserved_case_rows"] += 1
                else:
                    db.add(
                        Case(
                            slug=slug,
                            title=title,
                            jurisdiction=jurisdiction,
                            domain_slug=domain_slug,
                            level_number=level_number,
                            case_json=case_json_str,
                        )
                    )
                    stats["created_case_rows"] += 1

        db.commit()
        return stats
    finally:
        if should_close:
            db.close()


if __name__ == "__main__":
    result = seed()
    print("Database seeding completed successfully:", result)
