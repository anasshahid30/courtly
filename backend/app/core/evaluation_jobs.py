"""Asynchronous, resumable evaluation jobs with genuine per-criterion progress.

A hearing's final evaluation runs on the fine-tuned 7B evaluator and can take
several minutes on a memory-constrained GPU. Running it inside the HTTP request
blocks the student at a spinner and loses all progress if they navigate away or
the backend restarts. This module runs the *same* validated evaluation off the
request, in a single background task per hearing, and records genuine progress
(criteria completed out of eight) in a durable ``evaluation_jobs`` row so that:

* the student can leave the page and the Reports/Progress pages pick the result
  up when it is ready;
* progress and the finished report survive a refresh and a backend restart;
* a failed run is retried against the same saved transcript, preserving the
  criteria already scored and never repeating a successful one;
* a duplicate request never starts a second run or writes a duplicate score.

The validated results are written to ``SessionCriterionAssessment`` /
``SessionScore`` by exactly the same deterministic logic as the synchronous
path. No score, evidence, or status is ever invented here; the job row holds
progress only.
"""

from __future__ import annotations

import json
import logging
import asyncio
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session as DbSession

from app.core.config import settings
from app.core.evaluation import CourtroomEvaluationService, EvaluationError
from app.core.roles import ROLE_GUEST
from app.core.scoring import REQUIRED_CRITERIA, final_outcome
from app.core.sequential_memory import sequential_evaluation_memory
from app.db import SessionLocal
from app.models import (
    EvaluationJob,
    LevelProgress,
    SessionCriterionAssessment,
    SessionScore,
    User,
)
from app.models import Session as SessionModel

logger = logging.getLogger("courtly.evaluation_jobs")

EARLY_FINALIZING = "EARLY_FINALIZING"
EARLY_COMPLETED = "EARLY_COMPLETED"

# In-process registry of running worker tasks keyed by session id. All requests
# share one asyncio event loop, so the check-and-set in start_job runs without
# interleaving and a second request never starts a duplicate evaluation.
_tasks: dict[int, asyncio.Task] = {}


def _local_evaluator_control_url(llm_client: Any) -> tuple[str, str] | None:
    """Return the authenticated control base and key for the local 7B only.

    Tests, mock clients, hosted providers, and the courtroom model do not use
    the lifecycle API. Restricting this to the configured loopback evaluator
    prevents credentials from being sent to an unrelated endpoint.
    """
    base_url = (getattr(llm_client, "base_url", None) or "").strip()
    configured_url = (settings.LLM_EVALUATOR_BASE_URL or "").strip()
    if not base_url or not configured_url or base_url.rstrip("/") != configured_url.rstrip("/"):
        return None
    parsed = urllib.parse.urlsplit(base_url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        return None
    key = (settings.LLM_EVALUATOR_API_KEY or "").strip()
    if not key:
        raise RuntimeError("The local evaluator control key is not configured.")
    path = parsed.path.rstrip("/")
    if path.endswith("/v1"):
        path = path[:-3]
    base = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path.rstrip("/"), "", ""))
    return base, key


def _post_evaluator_control(base: str, key: str, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    body = json.dumps(payload or {}).encode("utf-8")
    request = urllib.request.Request(
        f"{base}/lease/{action}",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        # Do not include URL/key/header data in the exception surfaced to a user.
        raise RuntimeError(f"Local evaluator lease {action} request failed ({type(exc).__name__}).") from exc
    if not isinstance(result, dict):
        raise RuntimeError(f"Local evaluator lease {action} returned an invalid response.")
    return result


def _acquire_evaluator_lease(llm_client: Any) -> tuple[str, str, str, float] | None:
    control = _local_evaluator_control_url(llm_client)
    if control is None:
        return None
    base, key = control
    result = _post_evaluator_control(base, key, "acquire")
    lease_id = result.get("lease_id")
    ttl_s = float(result.get("ttl_s") or 0)
    if not isinstance(lease_id, str) or not lease_id or ttl_s < 15:
        raise RuntimeError("Local evaluator returned an invalid lease.")
    return base, key, lease_id, ttl_s


def _renew_evaluator_lease(base: str, key: str, lease_id: str) -> bool:
    result = _post_evaluator_control(base, key, "renew", {"lease_id": lease_id})
    return bool(result.get("renewed"))


def _release_evaluator_lease(base: str, key: str, lease_id: str) -> None:
    _post_evaluator_control(base, key, "release", {"lease_id": lease_id})


async def _keep_evaluator_lease_alive(base: str, key: str, lease_id: str, ttl_s: float) -> None:
    interval = min(60.0, max(5.0, ttl_s / 3.0))
    while True:
        await asyncio.sleep(interval)
        try:
            if not await asyncio.to_thread(_renew_evaluator_lease, base, key, lease_id):
                logger.warning("Local evaluator lease was no longer active; the server may have restarted.")
                return
        except Exception as exc:  # noqa: BLE001 - retain the safety TTL and retry
            logger.warning("Could not renew local evaluator lease (%s); will retry.", type(exc).__name__)


def _now() -> datetime:
    return datetime.now(UTC)


def _touch(job: EvaluationJob, **fields: Any) -> None:
    for key, value in fields.items():
        setattr(job, key, value)
    job.updated_at = _now()


def _load_existing_values(db: DbSession, session_id: int) -> list[dict[str, Any]]:
    """Persisted assessments shaped for the evaluator's retry-preserve path."""
    rows = (
        db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id == session_id)
        .all()
    )
    values: list[dict[str, Any]] = []
    for assessment in rows:
        try:
            breakdown = json.loads(assessment.behaviour_breakdown_json or "null")
        except (TypeError, json.JSONDecodeError):
            breakdown = None
        values.append(
            {
                "criterion_code": assessment.criterion_code,
                "score": assessment.score,
                "assessment_status": assessment.assessment_status,
                "explanation": assessment.explanation,
                "feedback": assessment.feedback,
                "evidence_quote": assessment.evidence_quote,
                "assessment_method": assessment.assessment_method or "legacy",
                "rubric_version": assessment.rubric_version or "legacy",
                "behaviour_breakdown": breakdown,
                # The evaluator falls back to this raw string when the parsed
                # dict is absent, so preserved rows keep their provenance.
                "behaviour_breakdown_json": assessment.behaviour_breakdown_json,
            }
        )
    return values


def _persist_results(
    db: DbSession,
    session: SessionModel,
    user: User,
    scores_list: list[dict[str, Any]],
    early_evaluation: bool,
) -> None:
    """Upsert the validated rubric, session status, and eligible progress.

    This is the identical deterministic persistence used by the synchronous
    completion endpoint; it is duplicated here (not imported) only to keep the
    route module free of a back-import on this worker.
    """
    scores_dict = {
        s["criterion_code"]: float(s["score"])
        for s in scores_list
        if s.get("assessment_status") == "assessed" and s.get("score") is not None
    }
    scoring_complete = (
        len(scores_dict) == len(REQUIRED_CRITERIA) and set(scores_dict) == REQUIRED_CRITERIA
    )
    overall, passed = final_outcome(scores_list, early=early_evaluation)

    existing_assessment_by_code = {
        item.criterion_code: item
        for item in db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id == session.id)
        .all()
    }
    existing_score_by_code = {
        item.criterion_code: item
        for item in db.query(SessionScore)
        .filter(SessionScore.session_id == session.id)
        .all()
    }
    for s in scores_list:
        assessment = existing_assessment_by_code.get(s["criterion_code"])
        if assessment is None:
            assessment = SessionCriterionAssessment(
                session_id=session.id,
                criterion_code=s["criterion_code"],
            )
            db.add(assessment)
        assessment.assessment_status = s["assessment_status"]
        assessment.score = float(s["score"]) if s.get("score") is not None else None
        assessment.explanation = s["explanation"]
        assessment.feedback = s.get("feedback") or ""
        assessment.evidence_quote = s.get("evidence_quote")
        assessment.assessment_method = s.get("assessment_method") or "legacy"
        assessment.rubric_version = s.get("rubric_version") or "legacy"
        assessment.behaviour_breakdown_json = json.dumps(
            s.get("behaviour_breakdown") or [], ensure_ascii=False, separators=(",", ":")
        )
        if s.get("score") is not None:
            score_row = existing_score_by_code.get(s["criterion_code"])
            if score_row is None:
                score_row = SessionScore(
                    session_id=session.id,
                    criterion_code=s["criterion_code"],
                    score=float(s["score"]),
                    explanation=s["explanation"],
                )
                db.add(score_row)
            else:
                score_row.score = float(s["score"])
                score_row.explanation = s["explanation"]

    session.status = EARLY_COMPLETED if early_evaluation else "COMPLETED"
    db.add(session)

    is_demo_guest = user.role == ROLE_GUEST or bool(
        (getattr(user, "_jwt_claims", {}) or {}).get("is_guest")
    )
    if not early_evaluation and scoring_complete and not is_demo_guest:
        lp = (
            db.query(LevelProgress)
            .filter(
                LevelProgress.user_id == user.id,
                LevelProgress.level_number == session.level_number,
            )
            .first()
        )
        if not lp:
            lp = LevelProgress(
                user_id=user.id,
                level_number=session.level_number,
                status="IN_PROGRESS",
                attempts=0,
                best_score=None,
            )
            db.add(lp)
        lp.attempts += 1
        if lp.best_score is None or overall > lp.best_score:
            lp.best_score = overall
        if passed:
            lp.status = "PASSED"
        elif lp.status != "PASSED":
            lp.status = "IN_PROGRESS"

    db.commit()


def _resolve_evaluator_client():
    """The evaluator LLM client, honoring a test dependency override if present.

    Mirrors the ``get_evaluator_llm_service`` FastAPI dependency so an async-path
    test can inject a mock evaluator exactly as it does for the synchronous route.
    """
    try:
        from app.deps import get_evaluator_llm_service
        from app.main import app as _app

        override = _app.dependency_overrides.get(get_evaluator_llm_service)
        if override is not None:
            return override()
    except Exception:  # noqa: BLE001 - fall back to the real client
        pass
    from app.core.llm import get_llm_client

    return get_llm_client(agent="evaluator")


def run_job_sync(session_id: int) -> None:
    """Run a hearing's evaluation worker to completion on a fresh event loop.

    For tests and non-async callers. Production uses ``start_job``, which
    schedules the same worker on the running loop.
    """
    asyncio.run(_run_evaluation(session_id))


def _make_progress_cb(session_id: int):
    """Return a callback that records per-criterion progress on its own session.

    Progress is committed on a short-lived connection so the status endpoint
    observes it immediately, independent of the worker's own transaction.
    """

    def progress_cb(completed: int, current_code: str | None) -> None:
        pdb = SessionLocal()
        try:
            job = (
                pdb.query(EvaluationJob)
                .filter(EvaluationJob.session_id == session_id)
                .first()
            )
            if job is not None:
                job.criteria_completed = max(0, min(int(completed), job.criteria_total))
                job.current_criterion = current_code
                job.updated_at = _now()
                pdb.commit()
        except Exception:  # noqa: BLE001 - a transient lock must not break scoring
            pdb.rollback()
        finally:
            pdb.close()

    return progress_cb


def _failure_detail(exc: Exception) -> str:
    """Map a worker failure to a non-sensitive, actionable student message.

    EvaluationError carries deterministic schema/validation wording that is
    already safe to show. Transient connectivity or timeout failures to the
    local evaluator are retryable and must not read as a permanent failure —
    an evaluation that simply takes several minutes should never look broken.
    Anything else stays generic so no internal detail leaks.
    """
    if isinstance(exc, EvaluationError):
        return str(exc)
    name = type(exc).__name__
    module = type(exc).__module__ or ""
    text = str(exc).lower()
    transient = (
        module.startswith("httpx")
        and any(tag in name for tag in ("Connect", "Timeout", "Transport", "Read"))
    ) or isinstance(exc, (ConnectionError, TimeoutError))
    transient = transient or any(
        tag in text
        for tag in ("timed out", "timeout", "connection refused", "unreachable", "failed to connect")
    )
    if transient:
        return (
            "The evaluation service was temporarily unreachable or timed out before it "
            "finished. Your hearing and all submissions are saved and no score was recorded. "
            "Please retry — this is usually brief."
        )
    return "Courtroom evaluation failed; no score was saved."


async def _run_evaluation(session_id: int) -> None:
    """Worker body: run the validated evaluation and persist, updating the job."""
    db = SessionLocal()
    lease: tuple[str, str, str, float] | None = None
    lease_renewal_task: asyncio.Task | None = None
    try:
        job = (
            db.query(EvaluationJob)
            .filter(EvaluationJob.session_id == session_id)
            .first()
        )
        if job is None:
            return
        session = db.get(SessionModel, session_id)
        user = db.get(User, job.user_id)
        if session is None or user is None:
            _touch(
                job,
                status="failed",
                error_detail="Session or account no longer exists.",
                current_criterion=None,
                finished_at=_now(),
            )
            db.commit()
            return

        evaluation_mode = job.evaluation_mode or settings.EVALUATOR_MODE
        early_evaluation = bool(job.early_evaluation)
        # This is a trusted server-side job. The guest-token/session binding was
        # already enforced when the hearing was created and when the deferred
        # evaluation was enqueued, so the owning user is known to be bound to
        # this exact session. The context builder re-checks that binding from a
        # request JWT, which a worker-reconstructed user does not carry; supply
        # the binding we already hold so a guest hearing can be evaluated here
        # exactly as a registered one is. The HTTP request path is unchanged, so
        # its guest isolation is not weakened.
        if getattr(user, "role", None) == "guest" and not getattr(user, "_jwt_claims", None):
            user._jwt_claims = {"is_guest": True, "session_id": session.id}
        _touch(job, status="running", attempts=job.attempts + 1, error_detail=None)
        db.commit()

        existing_values = _load_existing_values(db, session_id)
        llm_client = _resolve_evaluator_client()
        progress_cb = _make_progress_cb(session_id)

        # Pin the local 7B resident for the whole job so it is not unloaded (and
        # the serving process not relaunched) between the sequential criterion
        # calls. Best-effort: no-op for the test mock or a non-local evaluator.
        lease = await asyncio.to_thread(_acquire_evaluator_lease, llm_client)
        if lease is not None:
            base, key, lease_id, ttl_s = lease
            lease_renewal_task = asyncio.create_task(
                _keep_evaluator_lease_alive(base, key, lease_id, ttl_s)
            )

        try:
            async with sequential_evaluation_memory(evaluation_mode=evaluation_mode):
                scores_list = await CourtroomEvaluationService(
                    llm_client, evaluation_mode=evaluation_mode
                ).evaluate(
                    session_id,
                    user,
                    db,
                    existing_assessments=existing_values,
                    progress_cb=progress_cb,
                )
        except Exception as exc:  # noqa: BLE001 - record the failure, keep retryable
            db.rollback()
            retry_session = db.get(SessionModel, session_id)
            if (
                early_evaluation
                and retry_session is not None
                and retry_session.status == EARLY_FINALIZING
            ):
                retry_session.status = "IN_PROGRESS"
                db.add(retry_session)
                db.commit()
            detail = _failure_detail(exc)
            failed_job = (
                db.query(EvaluationJob)
                .filter(EvaluationJob.session_id == session_id)
                .first()
            )
            if failed_job is not None:
                _touch(
                    failed_job,
                    status="failed",
                    error_detail=detail[:2000],
                    current_criterion=None,
                    finished_at=_now(),
                )
                db.commit()
            # Keep the real exception type/message in the server log for
            # diagnosis; the student-facing error_detail stays non-sensitive.
            logger.warning(
                "Evaluation job for session %s failed (%s): %s",
                session_id,
                type(exc).__name__,
                str(exc)[:300],
            )
            return

        _persist_results(db, session, user, scores_list, early_evaluation)

        done_job = (
            db.query(EvaluationJob)
            .filter(EvaluationJob.session_id == session_id)
            .first()
        )
        if done_job is not None:
            assessed = sum(
                1 for s in scores_list if s.get("assessment_status") == "assessed"
            )
            _touch(
                done_job,
                status="succeeded",
                criteria_completed=len(scores_list),
                current_criterion=None,
                error_detail=None,
                finished_at=_now(),
            )
            db.commit()
            logger.info(
                "Evaluation job for session %s succeeded (%s/%s assessed)",
                session_id,
                assessed,
                len(scores_list),
            )
    except Exception:  # noqa: BLE001 - never let a worker crash silently
        logger.exception("Unexpected failure in evaluation worker for session %s", session_id)
        try:
            db.rollback()
            crashed = (
                db.query(EvaluationJob)
                .filter(EvaluationJob.session_id == session_id)
                .first()
            )
            if crashed is not None and crashed.status == "running":
                _touch(
                    crashed,
                    status="failed",
                    error_detail="The evaluation worker stopped unexpectedly. Please retry.",
                    current_criterion=None,
                    finished_at=_now(),
                )
                db.commit()
        except Exception:  # noqa: BLE001
            pass
    finally:
        if lease_renewal_task is not None:
            lease_renewal_task.cancel()
            try:
                await lease_renewal_task
            except asyncio.CancelledError:
                pass
        if lease is not None:
            base, key, lease_id, _ttl_s = lease
            try:
                await asyncio.to_thread(_release_evaluator_lease, base, key, lease_id)
            except Exception as exc:  # noqa: BLE001 - log cleanup failure without masking job result
                logger.warning(
                    "Could not release local evaluator lease for session %s (%s).",
                    session_id,
                    type(exc).__name__,
                )
        db.close()
        _tasks.pop(session_id, None)


def get_or_create_job(
    db: DbSession,
    session: SessionModel,
    user_id: int,
    *,
    evaluation_mode: str,
    early_evaluation: bool,
) -> EvaluationJob:
    """Return the hearing's job row, creating or re-queuing a failed one."""
    job = (
        db.query(EvaluationJob)
        .filter(EvaluationJob.session_id == session.id)
        .first()
    )
    if job is None:
        job = EvaluationJob(
            session_id=session.id,
            user_id=user_id,
            status="queued",
            evaluation_mode=evaluation_mode,
            early_evaluation=1 if early_evaluation else 0,
            criteria_total=len(REQUIRED_CRITERIA),
            criteria_completed=0,
            acknowledged=0,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
    elif job.status == "failed":
        # Retry against the same saved transcript, preserving scored criteria.
        _touch(
            job,
            status="queued",
            error_detail=None,
            current_criterion=None,
            finished_at=None,
            acknowledged=0,
            evaluation_mode=evaluation_mode,
            early_evaluation=1 if early_evaluation else 0,
        )
        db.commit()
        db.refresh(job)
    return job


def start_job(session_id: int) -> None:
    """Schedule the worker on the running event loop (idempotent per hearing)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.warning("start_job(%s) called with no running loop; skipping", session_id)
        return
    task = _tasks.get(session_id)
    if task is not None and not task.done():
        return
    _tasks[session_id] = loop.create_task(_run_evaluation(session_id))


def job_status_payload(db: DbSession, session: SessionModel) -> dict[str, Any]:
    """Durable status for a hearing's evaluation, including restart-survival."""
    job = (
        db.query(EvaluationJob)
        .filter(EvaluationJob.session_id == session.id)
        .first()
    )
    assessments = (
        db.query(SessionCriterionAssessment)
        .filter(SessionCriterionAssessment.session_id == session.id)
        .all()
    )
    codes = {a.criterion_code for a in assessments}
    report_ready = len(codes) == len(REQUIRED_CRITERIA) and codes == REQUIRED_CRITERIA
    total = len(REQUIRED_CRITERIA)

    if job is not None:
        status_value = job.status
        completed = job.criteria_completed
        current = job.current_criterion
        error = job.error_detail
        total = job.criteria_total or total
    elif report_ready:
        status_value = "succeeded"
        completed = total
        current = None
        error = None
    else:
        status_value = "none"
        completed = len(codes)
        current = None
        error = None

    # A finished report is authoritative regardless of the job's own field.
    if report_ready:
        status_value = "succeeded"
        completed = total

    return {
        "session_id": session.id,
        "status": status_value,
        "criteria_total": total,
        "criteria_completed": max(0, min(int(completed or 0), total)),
        "current_criterion": current,
        "error": error,
        "report_ready": report_ready,
        "session_status": session.status,
    }


def recover_pending_jobs() -> list[int]:
    """Re-queue jobs left running/queued by a previous process, for restart resume."""
    db = SessionLocal()
    try:
        jobs = (
            db.query(EvaluationJob)
            .filter(EvaluationJob.status.in_(("queued", "running")))
            .all()
        )
        session_ids: list[int] = []
        for job in jobs:
            # An interrupted run left no complete rubric; re-queue it. The
            # evaluator preserves any criteria that were already validated.
            assessments = (
                db.query(SessionCriterionAssessment)
                .filter(SessionCriterionAssessment.session_id == job.session_id)
                .all()
            )
            codes = {a.criterion_code for a in assessments}
            if codes == REQUIRED_CRITERIA and not any(
                a.assessment_status == "not_assessed" for a in assessments
            ):
                _touch(job, status="succeeded", current_criterion=None, finished_at=_now())
                continue
            _touch(job, status="queued", current_criterion=None)
            session_ids.append(job.session_id)
        db.commit()
        return session_ids
    finally:
        db.close()
