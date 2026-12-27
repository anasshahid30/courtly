"""Asynchronous, resumable evaluation jobs: progress, persistence, dedup, retry."""

import uuid

from fastapi.testclient import TestClient

from app.core import evaluation_jobs
from app.db import SessionLocal
from app.deps import get_evaluator_llm_service
from app.main import app
from app.models import EvaluationJob, SessionCriterionAssessment
from app.models import Session as SessionModel
from app.seed import seed
from tests.scoring_helpers import prepare_completed_hearing

client = TestClient(app)


def _register_and_create_session() -> tuple[dict, int]:
    seed()
    email = f"async-eval-{uuid.uuid4().hex[:10]}@example.com"
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Async Eval"},
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/sessions", headers=headers, json={"case_slug": "contract-breach-demo"}
    )
    return headers, created.json()["id"]


def _run_pending_job(session_id: int, evaluator) -> None:
    """Drive the queued worker to completion with the mock evaluator injected."""
    previous = app.dependency_overrides.get(get_evaluator_llm_service)
    app.dependency_overrides[get_evaluator_llm_service] = lambda: evaluator
    try:
        evaluation_jobs.run_job_sync(session_id)
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_evaluator_llm_service, None)
        else:
            app.dependency_overrides[get_evaluator_llm_service] = previous


def test_deferred_completion_enqueues_job_then_worker_persists_full_report():
    headers, session_id = _register_and_create_session()
    evaluator = prepare_completed_hearing(session_id)

    # The deferred request returns immediately with a job, writing no scores yet.
    response = client.post(
        f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["evaluation_async"] is True
    assert body["status"] in {"queued", "running", "succeeded"}
    assert body["report_ready"] is False
    assert body["criteria_total"] == 8

    with SessionLocal() as db:
        job = db.query(EvaluationJob).filter(EvaluationJob.session_id == session_id).first()
        assert job is not None
        assert db.query(SessionCriterionAssessment).filter(
            SessionCriterionAssessment.session_id == session_id
        ).count() == 0

    # Run the background worker (started on the live loop in production).
    _run_pending_job(session_id, evaluator)

    status = client.get(f"/api/v1/sessions/{session_id}/evaluation", headers=headers)
    assert status.status_code == 200
    payload = status.json()
    assert payload["status"] == "succeeded"
    assert payload["report_ready"] is True
    assert payload["criteria_completed"] == 8

    report = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
    assert report.status_code == 200
    assert len(report.json()["criterion_scores"]) == 8
    assert report.json()["overall_score"] == 88.0


def test_duplicate_deferred_requests_do_not_duplicate_job_or_scores():
    headers, session_id = _register_and_create_session()
    evaluator = prepare_completed_hearing(session_id)

    first = client.post(f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers)
    second = client.post(f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers)
    assert first.status_code == 200 and second.status_code == 200

    with SessionLocal() as db:
        assert db.query(EvaluationJob).filter(
            EvaluationJob.session_id == session_id
        ).count() == 1

    _run_pending_job(session_id, evaluator)

    # A deferred request after completion reports the finished report, not a rerun.
    third = client.post(f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers)
    assert third.status_code == 200
    with SessionLocal() as db:
        assert db.query(SessionCriterionAssessment).filter(
            SessionCriterionAssessment.session_id == session_id
        ).count() == 8
        assert db.query(EvaluationJob).filter(
            EvaluationJob.session_id == session_id
        ).count() == 1


def test_failed_job_is_retryable_and_preserves_assessed_criteria():
    headers, session_id = _register_and_create_session()
    prepare_completed_hearing(session_id)

    # Enqueue, then force the job into a failed state as an interrupted run would.
    client.post(f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers)
    with SessionLocal() as db:
        job = db.query(EvaluationJob).filter(EvaluationJob.session_id == session_id).first()
        job.status = "failed"
        job.error_detail = "simulated interruption"
        db.commit()

    status = client.get(f"/api/v1/sessions/{session_id}/evaluation", headers=headers)
    assert status.json()["status"] == "failed"

    # A new deferred request re-queues the same job (no duplicate row).
    retry = client.post(f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers)
    assert retry.json()["status"] in {"queued", "running"}
    with SessionLocal() as db:
        assert db.query(EvaluationJob).filter(
            EvaluationJob.session_id == session_id
        ).count() == 1
        assert db.query(EvaluationJob).filter(
            EvaluationJob.session_id == session_id
        ).first().error_detail is None

    evaluator = prepare_completed_hearing(session_id)
    _run_pending_job(session_id, evaluator)
    assert client.get(
        f"/api/v1/sessions/{session_id}/evaluation", headers=headers
    ).json()["report_ready"] is True


def test_pending_and_acknowledge_endpoints_surface_ready_report_once():
    headers, session_id = _register_and_create_session()
    evaluator = prepare_completed_hearing(session_id)
    client.post(f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers)
    _run_pending_job(session_id, evaluator)

    pending = client.get("/api/v1/me/evaluations/pending", headers=headers)
    assert pending.status_code == 200
    ready_ids = [entry["session_id"] for entry in pending.json()["ready"]]
    assert session_id in ready_ids

    ack = client.post(f"/api/v1/sessions/{session_id}/evaluation/acknowledge", headers=headers)
    assert ack.status_code == 200

    pending_after = client.get("/api/v1/me/evaluations/pending", headers=headers)
    ready_after = [entry["session_id"] for entry in pending_after.json()["ready"]]
    assert session_id not in ready_after


def test_recover_pending_jobs_requeues_interrupted_run():
    headers, session_id = _register_and_create_session()
    evaluator = prepare_completed_hearing(session_id)
    client.post(f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers)

    # Simulate a crash mid-run: a job left "running" with no persisted rubric.
    with SessionLocal() as db:
        job = db.query(EvaluationJob).filter(EvaluationJob.session_id == session_id).first()
        job.status = "running"
        db.commit()

    requeued = evaluation_jobs.recover_pending_jobs()
    assert session_id in requeued
    with SessionLocal() as db:
        assert db.query(EvaluationJob).filter(
            EvaluationJob.session_id == session_id
        ).first().status == "queued"

    _run_pending_job(session_id, evaluator)
    assert client.get(
        f"/api/v1/sessions/{session_id}/evaluation", headers=headers
    ).json()["report_ready"] is True


def _create_guest_session() -> tuple[dict, int]:
    seed()
    data = client.post(
        "/api/v1/auth/guest", json={"case_slug": "contract_breach_demo"}
    ).json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return headers, data["session_id"]


def test_worker_evaluates_a_guest_hearing_without_token_binding_403():
    """A deferred guest evaluation runs in the trusted worker. The worker
    reconstructs the owning user from the database (no request JWT), so the
    context builder's guest-token/session binding check must still pass for the
    hearing the job is bound to — otherwise every guest hearing would fail with
    a 403 that surfaces to the student as a generic evaluation failure."""
    headers, session_id = _create_guest_session()
    evaluator = prepare_completed_hearing(session_id)

    response = client.post(
        f"/api/v1/sessions/{session_id}/complete?defer=true", headers=headers
    )
    assert response.status_code == 200
    assert response.json()["evaluation_async"] is True

    _run_pending_job(session_id, evaluator)

    with SessionLocal() as db:
        job = (
            db.query(EvaluationJob)
            .filter(EvaluationJob.session_id == session_id)
            .first()
        )
        assert job is not None
        assert job.status == "succeeded", f"guest evaluation failed: {job.error_detail}"
        assert job.error_detail is None
        assessed = (
            db.query(SessionCriterionAssessment)
            .filter(SessionCriterionAssessment.session_id == session_id)
            .count()
        )
        assert assessed == 8
