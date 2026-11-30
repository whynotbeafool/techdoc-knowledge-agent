"""Replay the lexical gate with frozen translations on the English retrieval development cache."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.compare_dev_replays import EN, EN_REPLAY, SPLIT, file_hash  # noqa: E402
from scripts.replay_selective import (  # noqa: E402
    generation_config,
    join_inputs,
    load_rows,
    replay_development,
    replay_policy,
    validate_development_report,
)

DESIGN = ROOT / "research/query-language-dev-v1"


def load_gate_inputs():
    cache_file = EN / "generation/cache-21.jsonl"
    review_file = EN / "generation/response-review.jsonl"
    queries_file = DESIGN / "queries.en.jsonl"
    for lock, inputs in (
        (EN / "replay/LOCK.json", [EN_REPLAY, SPLIT, EN / "generation/LOCK.json"]),
        (EN / "generation/LOCK.json", [EN / "LOCK.json", cache_file, review_file]),
        (EN / "LOCK.json", [DESIGN / "LOCK.json"]),
        (DESIGN / "LOCK.json", [queries_file]),
    ):
        hashes = json.loads(lock.read_bytes())["sha256"]
        for path in inputs:
            if file_hash(path) != hashes[path.relative_to(ROOT).as_posix()]:
                raise ValueError(f"Frozen input changed: {path.name}")
    split, cache, reviews, queries = map(load_rows, (SPLIT, cache_file, review_file, queries_file))
    if len(split) != 21 or queries.keys() != split.keys() or any(r["split"] != "dev" for r in split.values()):
        raise ValueError("Expected the 21 frozen development IDs")
    previous = json.loads(EN_REPLAY.read_bytes())
    validate_development_report(previous)
    if generation_config(cache) != previous["generation_config"] or not previous["labels_complete"]:
        raise ValueError("Generator or review provenance changed")
    original = join_inputs(cache, reviews, split)
    # replay_policy consumes this text only for the gate. Both arms reuse the original cached response.
    translated = [dict(row, question=queries[row["question_id"]]["query_en"]) for row in original]
    return original, translated, reviews, previous


def point_counts(policy):
    metrics = policy["summary"]["metrics"]
    return {
        "t": policy["score_threshold"],
        "u": policy["lexical_threshold"],
        "calls": policy["generation_call_n"],
        "scheduled": metrics["answer_coverage"]["denominator"],
        "attempts": metrics["answer_coverage"]["numerator"],
        "errors": metrics["selective_risk"]["numerator"],
        "valid_answers": metrics["end_to_end_valid_response_rate"]["numerator"],
    }


def same_outcomes(a, b):
    def decisions(p):
        return [(e["question_id"], e["allow_generation"]) for e in p["events"]]

    return a["summary"] == b["summary"] and decisions(a) == decisions(b)


def evaluate():
    original, translated, reviews, previous = load_gate_inputs()
    point = previous["selections"]["C"]["0.5"]["selected"]
    if point is None:
        raise ValueError("The reference experiment has no 50% C operating point")
    controls = {}
    for key, rows in (("original", original), ("translated", translated)):
        controls[key], _ = replay_policy(
            rows,
            strategy="C",
            score_threshold=point["score_threshold"],
            lexical_threshold=point["lexical_threshold"],
        )
    if controls["original"] != point:
        raise ValueError("Original gate did not reproduce the entire frozen operating point")
    changed = replay_development(translated)
    if (
        changed["score_grid"] != previous["score_grid"]
        or changed["lexical_grid"] != previous["lexical_grid"]
        or not same_outcomes(previous["baseline"], changed["baseline"])
    ):
        raise ValueError("A decisions or threshold grid changed")
    for b, ref, c0 in zip(
        changed["candidates"]["B"],
        previous["candidates"]["B"],
        (p for p in changed["candidates"]["C"] if p["lexical_threshold"] == 0),
        strict=True,
    ):
        if not (
            b["score_threshold"] == ref["score_threshold"] == c0["score_threshold"]
            and same_outcomes(b, ref)
            and same_outcomes(b, c0)
        ):
            raise ValueError("B or disabled lexical gate changed decisions")
    grid = []
    for p in changed["candidates"]["C"]:
        admitted = {e["question_id"] for e in p["events"] if e["allow_generation"]}
        grid.append(
            {
                **point_counts(p),
                "admits_next019_blocks_next020": "next019" in admitted and "next020" not in admitted,
            }
        )
    selected = changed["selections"]["C"]["0.5"]["selected"]
    # B at this dataset's original feasible 50% point is in the new grid as C with u=0.
    if selected is None:
        raise ValueError("The feasible B control was lost from the translated C grid")
    events = []
    for old, new, tuned in zip(
        point["events"], controls["translated"]["events"], selected["events"], strict=True
    ):
        qid = old["question_id"]
        if qid != new["question_id"] or qid != tuned["question_id"]:
            raise ValueError("Paired decisions differ in question ordering")
        events.append(
            {
                "question_id": qid,
                "cached_behavior": reviews[qid]["labels"]["behavior"],
                "original_features": old["features"],
                "translated_features": new["features"],
                "old_gate_allows": old["allow_generation"],
                "translated_fixed_allows": new["allow_generation"],
                "translated_selected_allows": tuned["allow_generation"],
            }
        )
    return {
        "scope": (
            "exploratory, same English retrieval dev cache, original or translated text only in the gate"
        ),
        "generation_calls": 0,
        "heldout_questions": 0,
        "fixed_C": {k: point_counts(p) for k, p in controls.items()},
        "selected_C_at_50pct": {"original": point_counts(point), "translated": point_counts(selected)},
        "unchanged_B_and_disabled_C_cutoffs": len(changed["score_grid"]),
        "translated_C_grid": grid,
        "paired_events": events,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = evaluate()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(report, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")
