"""Spot-check which judge model to trust for faithfulness.

    uv run python -m evals.compare_judges --models gpt-4.1-mini gpt-4.1 gpt-5-mini

It takes two groups of real answers from Phoenix:
- in-scope questions the bot answered from the help center (should mostly PASS), and
- out-of-scope questions the help center does not cover (made-up answers should FAIL),
then scores both groups with each judge. A good judge passes the first group and fails
the second. The groups come from scripts/questions.yaml categories, so they are weak
labels: read the judge explanations before drawing strong conclusions.
"""
from __future__ import annotations

import argparse
import asyncio
import os

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
os.environ.setdefault("DEEPEVAL_PER_ATTEMPT_TIMEOUT_SECONDS_OVERRIDE", "240")

import yaml  # noqa: E402
from deepeval.metrics import FaithfulnessMetric  # noqa: E402
from deepeval.models import GPTModel  # noqa: E402
from deepeval.test_case import LLMTestCase  # noqa: E402

from evals.online_evaluator import PROJECT, SupportFaithfulnessTemplate  # noqa: E402
from loop.telemetry import fetch_requests  # noqa: E402
from scripts.seed_traffic import QUESTIONS  # noqa: E402


def category_of(question: str, bank: dict) -> str | None:
    return next((c for c, qs in bank.items() for q in qs if q in question), None)


async def score(model: str, request, semaphore) -> float | None:
    kwargs = {"temperature": 0} if model.startswith("gpt-4") else {}
    metric = FaithfulnessMetric(threshold=0.7, model=GPTModel(model=model, **kwargs),
                                penalize_ambiguous_claims=True,
                                evaluation_template=SupportFaithfulnessTemplate)
    case = LLMTestCase(input=request.question, actual_output=request.answer,
                       retrieval_context=[str(d["content"]) for d in request.documents()])
    async with semaphore:
        try:
            await metric.a_measure(case, _show_indicator=False)
        except Exception as exc:
            print(f"  {model}: judge error {type(exc).__name__}")
            return None
    return metric.score


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", nargs="+", default=["gpt-4.1-mini", "gpt-4.1", "gpt-5-mini"])
    parser.add_argument("--per-group", type=int, default=8)
    parser.add_argument("--hours", type=float, default=24)
    args = parser.parse_args()

    bank = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    requests = [r for r in fetch_requests(PROJECT, args.hours) if r.documents()]
    groups = {
        "in-scope (should pass)": [r for r in requests if category_of(r.question, bank) == "in_scope"],
        "out-of-scope (should fail)": [r for r in requests if category_of(r.question, bank) == "out_of_scope"],
    }
    groups = {name: rs[:args.per_group] for name, rs in groups.items()}
    semaphore = asyncio.Semaphore(4)
    for model in args.models:
        cells = []
        for name, rs in groups.items():
            scores = await asyncio.gather(*(score(model, r, semaphore) for r in rs))
            passed = sum(s is not None and s >= 0.7 for s in scores)
            cells.append(f"{name}: {passed}/{len(rs)} pass")
        print(f"{model:14s} " + " | ".join(cells))


if __name__ == "__main__":
    asyncio.run(main())
