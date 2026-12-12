import json
from collections.abc import Iterable
from pathlib import Path

_LEVEL_CONFIG_PATH = Path(__file__).resolve().parents[3] / "shared" / "learning_levels.json"
_LEVEL_CONFIG = json.loads(_LEVEL_CONFIG_PATH.read_text(encoding="utf-8"))
LEVEL_PASS_THRESHOLDS = {int(k): int(v) for k, v in _LEVEL_CONFIG["pass_thresholds"].items()}
PASS_THRESHOLD = LEVEL_PASS_THRESHOLDS[5]  # Backward-compatible name for the final-level threshold.
CERTIFICATE_THRESHOLD = int(_LEVEL_CONFIG["certificate_threshold"])
FINAL_LEVEL = int(_LEVEL_CONFIG["final_level"])
LEVEL_GUIDANCE = {int(k): v for k, v in _LEVEL_CONFIG["guidance"].items()}


def level_passed(score: float | None, level_number: int = FINAL_LEVEL) -> bool:
    """
    Check a score against the shared progression threshold for its level.
    """
    if score is None:
        return False
    return score >= LEVEL_PASS_THRESHOLDS.get(level_number, PASS_THRESHOLD)


def level_guidance(level_number: int) -> str:
    """Return explicit, accuracy-preserving participant guidance for a level."""
    return LEVEL_GUIDANCE.get(level_number, LEVEL_GUIDANCE[FINAL_LEVEL])


def certificate_eligible(
    passed_levels: Iterable[int] | None,
    best_scores: list[float | int] | None,
) -> bool:
    """
    Returns True only if {1, 2, 3, 4, 5} is a subset of the passed set
    AND the average of the best scores is at least 90.
    """
    if not passed_levels or not best_scores:
        return False

    required_levels = {1, 2, 3, 4, 5}
    if not required_levels.issubset(set(passed_levels)):
        return False

    if len(best_scores) == 0:
        return False

    average_score = sum(best_scores) / len(best_scores)
    return average_score >= CERTIFICATE_THRESHOLD


def initialize_user_progress(db, user_id: int):
    """
    Initializes LevelProgress rows for a user (levels 1 to 5, status NOT_STARTED).
    For existing users with missing rows, creates the missing rows.
    """
    from app.models import LevelProgress

    existing = (
        db.query(LevelProgress)
        .filter(LevelProgress.user_id == user_id)
        .order_by(LevelProgress.level_number.asc())
        .all()
    )
    existing_levels = {p.level_number for p in existing}

    created_any = False
    progress_rows = list(existing)
    for level_num in range(1, FINAL_LEVEL + 1):
        if level_num not in existing_levels:
            progress = LevelProgress(
                user_id=user_id,
                level_number=level_num,
                status="NOT_STARTED",
                best_score=None,
                attempts=0,
            )
            db.add(progress)
            progress_rows.append(progress)
            created_any = True

    if created_any:
        db.commit()
        for p in progress_rows:
            db.refresh(p)

    return sorted(progress_rows, key=lambda p: p.level_number)
