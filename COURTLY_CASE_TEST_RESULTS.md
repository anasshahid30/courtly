# Courtly Levels 2–5 Test Results

**Date:** 27 December 2026

## Full backend suite

Run from `backend`:

```powershell
.\.venv\Scripts\python.exe -m pytest --basetemp .pytest-continuation-full -p no:cacheprovider -q
```

**Result:** 850 passed, 1 skipped, 7 warnings in 294.56 seconds. The warnings are Starlette/FastAPI deprecation notices for `HTTP_422_UNPROCESSABLE_ENTITY`; no test failed.

## Focused case bundle suite

Run from `backend`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_case_bundle_delivery.py --basetemp .pytest-continuation-run -p no:cacheprovider -q
```

**Result:** 5 passed in 27.83 seconds. Coverage includes active version routing, student-document delivery, access controls and blank visibility defaults.

## Additional checks

- Case indexing completed with 107 documents processed, 0 skipped, 310 chunks created, and no updates to existing chunks.
- A Python arithmetic assertion run passed all 18 checks. See [validation report](COURTLY_CASE_VALIDATION_REPORT.md).
- PyMuPDF opened all four case PDFs and extracted 57,995–95,526 characters per bundle; each contained the fictional simulation notice.
- Level 1 checksums matched the recorded baseline.

## Model evaluation is not release-validated

The assisted criterion evaluator is implemented as an opt-in mode, and preserves the real 7B model for classification. A previous assisted run reported 8/8 assessed criteria. The later three-way comparison (hybrid, strict 7B, assisted 7B) did not complete validly: hybrid calls timed out and 7B calls failed after evaluator API/OOM errors. After confirming the stale PID was stopped and port 8100 was free, the local evaluator was restarted. Its health check and authenticated model identity passed; a bad key was rejected with HTTP 401; a real one-word completion returned `OK` in 34.7 seconds. This confirms serving and authentication only, not criterion correctness or evidence grounding. No result from the failed comparison is reported as an accuracy score, and there is no demonstrated full, genuine six-stage hearing with a verified final performance report in this continuation. Keep `criterion_7b_assisted` opt-in pending a stable end-to-end run and review.
