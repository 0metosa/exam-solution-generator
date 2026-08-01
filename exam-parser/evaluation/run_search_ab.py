"""Run the search/no-search paired evaluation without changing production code."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.app.services.kb_service import format_kb_reference, search_kb
from backend.app.services.llm_service import is_hard_problem, solve_problem
from backend.app.services.mineru_service import extract_text
from backend.app.services.search_service import build_search_queries, search_all
from backend.app.services.reliability import StageFailure


CASES_PATH = ROOT / "evaluation" / "cases.json"
EXTRACTED_PATH = ROOT / "evaluation" / "extracted_cases.json"
RESULTS_PATH = ROOT / "evaluation" / "search_ab_results.json"


def save(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def extract_cases() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    completed = []
    for index, case in enumerate(cases, 1):
        started = time.perf_counter()
        result = extract_text(str(ROOT / case["image"]))
        problem_text = result.get("markdown", "") or result.get("text", "")
        graph_desc = result.get("graph_desc", "")
        if graph_desc:
            problem_text = f"{problem_text}\n\n【图形信息】\n{graph_desc}"
        item = dict(case)
        item["problem_text"] = problem_text.strip()
        item["extraction_seconds"] = round(time.perf_counter() - started, 3)
        item["extraction_error"] = result.get("error", "")
        completed.append(item)
        save(EXTRACTED_PATH, completed)
        print(f"EXTRACT {index}/{len(cases)} {case['id']} {item['extraction_seconds']}s chars={len(item['problem_text'])}", flush=True)


def run_ab(limit: int | None = None) -> None:
    cases = json.loads(EXTRACTED_PATH.read_text(encoding="utf-8"))
    if limit:
        cases = cases[:limit]
    existing = []
    if RESULTS_PATH.exists():
        existing = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        existing = [row for row in existing if not row.get("error")]
        save(RESULTS_PATH, existing)
    done = {(row["id"], row["variant"]) for row in existing}
    total = len(cases) * 2
    completed = len(done)
    for case_index, case in enumerate(cases):
        problem_text = case["problem_text"]
        subject = case["subject"]
        use_reasoner = is_hard_problem(problem_text, subject)
        try:
            kb_reference = format_kb_reference(search_kb(problem_text, subject))
        except Exception:
            kb_reference = ""

        search_started = time.perf_counter()
        try:
            queries = build_search_queries(problem_text, subject)
            search_results = search_all(queries, total=8) if queries else []
            search_error = ""
        except Exception as exc:
            queries, search_results, search_error = [], [], str(exc)
        search_seconds = round(time.perf_counter() - search_started, 3)

        variants = ["with_search", "without_search"] if case_index % 2 else ["without_search", "with_search"]
        for variant in variants:
            if (case["id"], variant) in done:
                continue
            references = search_results[:5] if variant == "with_search" else []
            started = time.perf_counter()
            try:
                output = solve_problem(
                    problem_text=problem_text,
                    search_results=references,
                    kb_reference=kb_reference,
                    subject=subject,
                    use_reasoner=use_reasoner,
                )
                error = ""
            except Exception as exc:
                output = ""
                if isinstance(exc, StageFailure):
                    error = json.dumps(exc.error.to_dict(), ensure_ascii=False)
                else:
                    error = repr(exc)
            generation_seconds = round(time.perf_counter() - started, 3)
            row = {
                "id": case["id"],
                "subject": subject,
                "gold_answer": case["gold_answer"],
                "problem_text": problem_text,
                "use_reasoner": use_reasoner,
                "variant": variant,
                "queries": queries if variant == "with_search" else [],
                "search_results": search_results[:5] if variant == "with_search" else [],
                "search_seconds": search_seconds if variant == "with_search" else 0.0,
                "search_error": search_error if variant == "with_search" else "",
                "generation_seconds": generation_seconds,
                "total_seconds": round(generation_seconds + (search_seconds if variant == "with_search" else 0.0), 3),
                "output": output,
                "error": error,
            }
            existing.append(row)
            save(RESULTS_PATH, existing)
            completed += 1
            print(
                f"RUN {completed}/{total} {case['id']} {variant} total={row['total_seconds']}s error={bool(error)}",
                flush=True,
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("extract", "run"))
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.phase == "extract":
        extract_cases()
    else:
        run_ab(args.limit)


if __name__ == "__main__":
    main()
