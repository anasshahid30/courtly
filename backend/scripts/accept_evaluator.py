"""Acceptance harness for the dedicated 7B criterion evaluator over a full transcript.

Runs the `criterion_7b` integration layer against a configured Ollama endpoint and
reports, per criterion: classification, deterministic score anchor, evidence refs,
whether evidence was bounded (long transcripts), latency, and the weighted overall
(over assessed criteria only, using the unchanged official weights).

Usage (after deploying courtly-evaluator-7b):
    JWT_SECRET=<any-32-chars> LLM_PROVIDER=ollama LLM_API_KEY=ollama \
    python -I backend/scripts/accept_evaluator.py <transcript.json> \
        [--model courtly-evaluator-7b] [--base-url http://127.0.0.1:11434/v1]

<transcript.json> shape:
    {"case": {"title": "...", "agreed_facts": [...], "disputed_facts": [...],
              "evidence_bundle": [{"id","title","description"}]},
     "transcript": [{"speaker_type": "learner"|"opposing_counsel"|..., "text": "..."}]}

This never writes to the database and never enables the mode for official marking.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.criterion_evaluation import CriterionClassificationEvaluator  # noqa: E402
from app.core.llm.httpx_client import HTTPXLLMClient  # noqa: E402
from app.core.scoring import CRITERION_WEIGHTS, calculate_provisional_score  # noqa: E402


def _context_from(doc: dict) -> SimpleNamespace:
    case = doc.get("case", {}) or {}
    evidence = [SimpleNamespace(id=e.get("id"), title=e.get("title", ""), description=e.get("description", ""),
                                date=e.get("date"), is_presented=e.get("is_presented", True))
                for e in (case.get("evidence_bundle") or [])]
    turns = [SimpleNamespace(speaker_type=t.get("speaker_type", ""), text=t.get("text", ""), sequence_no=i)
             for i, t in enumerate(doc.get("transcript") or [])]
    return SimpleNamespace(
        transcript=turns,
        case=SimpleNamespace(title=case.get("title", "Unknown"), evidence_bundle=evidence,
                             agreed_facts=case.get("agreed_facts") or [], disputed_facts=case.get("disputed_facts") or []),
        session=SimpleNamespace(student_role=doc.get("student_role", "unknown"), current_stage_name=doc.get("stage", "unknown")),
    )


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript", type=Path)
    ap.add_argument("--model", default="courtly-evaluator-7b")
    ap.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    ap.add_argument("--api-key", default="ollama")
    args = ap.parse_args()

    doc = json.loads(args.transcript.read_text(encoding="utf-8"))
    ctx = _context_from(doc)
    client = HTTPXLLMClient(api_key=args.api_key, base_url=args.base_url, model=args.model,
                            default_temperature=0.0, default_max_tokens=512, default_timeout_seconds=180.0)
    t0 = time.perf_counter()
    rows = await CriterionClassificationEvaluator(client).evaluate(ctx, model_label=args.model)
    dt = time.perf_counter() - t0

    print(f"model={args.model} endpoint={args.base_url} wall={dt:.1f}s")
    served = {(r.get('behaviour_breakdown') or {}).get('model') for r in rows}
    print(f"served model identity recorded: {served}  (confirm this is adapter-derived, not base)")
    for r in rows:
        bd = r.get("behaviour_breakdown") or {}
        print(f"  {r['criterion_code']:28s} {r['assessment_status']:13s} score={r['score']} "
              f"class={bd.get('classification')} bounded={bd.get('evidence_bounded')}")
    overall = calculate_provisional_score(rows)
    assessed = sum(r["assessment_status"] == "assessed" for r in rows)
    print(f"assessed={assessed}/{len(CRITERION_WEIGHTS)} provisional_overall={overall} "
          f"(PROVISIONAL anchors; not for official progression/certificates until calibrated)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
