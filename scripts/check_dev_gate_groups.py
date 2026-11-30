"""Choose 50%-coverage cutoffs on the remaining dev groups, then apply to one omitted dev group."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation.replay import replay_development, replay_policy  # noqa: E402
from app.evaluation.selective import selective_summary  # noqa: E402

ARMS = ("A", "B", "C_zh", "C_en")


def evaluate_groups(original_rows, translated_rows):
    """Both views use the same cached answer and labels. Only the text used by the lexical gate varies."""
    original = {r["question_id"]: r for r in original_rows}
    translated = {r["question_id"]: r for r in translated_rows}
    if (
        original.keys() != translated.keys()
        or len(original) != len(original_rows)
        or len(translated) != len(translated_rows)
    ):
        raise ValueError("Gate views require the same distinct IDs")
    for qid, r in original.items():
        if r["split"] != "dev" or {**translated[qid], "question": r["question"]} != r:
            raise ValueError("Development rows may differ only in gate question text")
    groups = sorted({r["group_id"] for r in original_rows})
    if len(groups) < 2:
        raise ValueError("Need at least two development groups")

    folds = []
    scored = {arm: [] for arm in ARMS}
    calls = {arm: 0 for arm in ARMS}
    for group in groups:
        omitted = sorted(q for q in original if original[q]["group_id"] == group)
        training = sorted(original.keys() - set(omitted))
        zh_fit = replay_development([original[q] for q in training])
        en_fit = replay_development([translated[q] for q in training])
        choices = {
            "A": {"status": "always_admit", "selected": {}},
            "B": zh_fit["selections"]["B"]["0.5"],
            "C_zh": zh_fit["selections"]["C"]["0.5"],
            "C_en": en_fit["selections"]["C"]["0.5"],
        }
        fold = {"omitted_group": group, "omitted_ids": omitted, "training_ids": training, "arms": {}}
        for arm, choice in choices.items():
            point = choice["selected"]
            result = {"fit_status": choice["status"], "thresholds": None, "evaluation": None}
            fold["arms"][arm] = result
            if point is None:
                continue
            thresholds = {}
            if arm != "A":
                thresholds = {k: point[k] for k in ("score_threshold", "lexical_threshold")}
                result["thresholds"] = thresholds
            view = translated if arm == "C_en" else original
            strategy = "C" if arm in ("C_en", "C_zh") else arm
            report, outcomes = replay_policy([view[q] for q in omitted], strategy=strategy, **thresholds)
            admitted = [e["question_id"] for e in report["events"] if e["allow_generation"]]
            result["evaluation"] = {
                "admitted_ids": admitted,
                "generation_call_n": report["generation_call_n"],
                "answer_coverage": report["summary"]["metrics"]["answer_coverage"],
                "selective_risk": report["summary"]["metrics"]["selective_risk"],
            }
            scored[arm].extend(outcomes)
            calls[arm] += len(admitted)
        folds.append(fold)

    pooled = {}
    for arm in ARMS:
        missing = sorted(original.keys() - {r["question_id"] for r in scored[arm]})
        undefined_risk = [
            f["omitted_group"]
            for f in folds
            if f["arms"][arm]["evaluation"] is not None
            and f["arms"][arm]["evaluation"]["selective_risk"]["value"] is None
        ]
        # An infeasible training fold leaves its development IDs unscored.
        metrics = None if missing else selective_summary(scored[arm])["metrics"]
        pooled[arm] = {
            "unevaluated_ids": missing,
            "undefined_risk_in_evaluated_groups": undefined_risk,
            "generation_call_n": None if missing else calls[arm],
            "metrics": metrics,
        }
    return {
        "scope": "Leave-one-group-out diagnostic on exposed development questions, one cached answer per ID",
        "min_training_coverage": 0.5,
        "dev_n": len(original),
        "dev_group_n": len(groups),
        "new_generation_calls": 0,
        "formal_test_questions_evaluated": 0,
        "pooled_out_of_fold": pooled,
        "folds": folds,
    }


if __name__ == "__main__":
    from scripts.check_gate_language import load_gate_inputs

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    original, translated, _, _ = load_gate_inputs()
    report = evaluate_groups(original, translated)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
