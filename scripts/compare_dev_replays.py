"""Compare the frozen Chinese and English retrieval policy replays on the same development IDs."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.replay_selective import (  # noqa: E402
    generation_config,
    join_inputs,
    load_rows,
    replay_policy,
    validate_development_report,
)

ZH = ROOT / "results/selective/reviewed-dev-v1"
EN = ROOT / "results/selective/query-language-dev-v1"
SPLIT = ZH / "requests/split.jsonl"
ZH_REPLAY = ZH / "generation/dev-replay.json"
EN_REPLAY = EN / "replay/dev-replay.json"
TARGETS = ("0.5", "0.25", "0.75")


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe(policy, reviews):
    metrics = policy["summary"]["metrics"]
    admitted = [e["question_id"] for e in policy["events"] if e["allow_generation"]]
    return {
        "score_threshold": policy["score_threshold"] if policy["strategy"] != "A" else None,
        "lexical_threshold": policy["lexical_threshold"] if policy["strategy"] == "C" else None,
        "answer_coverage": metrics["answer_coverage"],
        "selective_risk": metrics["selective_risk"],
        "generation_call_n": policy["generation_call_n"],
        "policy_refusal_n": len(reviews) - len(admitted),
        "generator_refusals_after_admission": [
            q for q in admitted if reviews[q]["labels"]["behavior"] == "refusal"
        ],
    }


def compare(english_replay):
    split = load_rows(SPLIT)
    if len(split) != 21 or any(r["split"] != "dev" for r in split.values()):
        raise ValueError("Require the 21 frozen development IDs")
    reports = {}
    joined = {}
    reviews = {}
    arms = {}
    for arm, directory, path in (("zh", ZH, ZH_REPLAY), ("en", EN, english_replay)):
        report = json.loads(path.read_bytes())
        validate_development_report(report)
        paths = {
            "cache": directory / "generation/cache-21.jsonl",
            "reviews": directory / "generation/response-review.jsonl",
            "split": SPLIT,
        }
        if (
            report["inputs_sha256"] != {k: file_hash(v) for k, v in paths.items()}
            or report["split_manifest"] != list(split.values())
            or report["remote_calls"] != 0
            or not report["labels_complete"]
        ):
            raise ValueError("Replay inputs, labels or scope differ from the development batch")
        cache = load_rows(paths["cache"])
        if generation_config(cache) != report["generation_config"]:
            raise ValueError("Generator configuration differs from cache")
        reviews[arm] = load_rows(paths["reviews"])
        joined[arm] = join_inputs(cache, reviews[arm], split)
        reports[arm] = report
        # Compare admissions as well as metrics for the protocol's same-score ablation.
        b_candidates = report["candidates"]["B"]
        disabled = [c for c in report["candidates"]["C"] if c["lexical_threshold"] == 0]
        for b, c in zip(b_candidates, disabled, strict=True):
            if (
                b["score_threshold"] != c["score_threshold"]
                or b["summary"] != c["summary"]
                or [(e["question_id"], e["allow_generation"]) for e in b["events"]]
                != [(e["question_id"], e["allow_generation"]) for e in c["events"]]
            ):
                raise ValueError("C with zero lexical threshold must reproduce B at each score cutoff")
        selected = {}
        for target in TARGETS:
            selected[target] = {}
            for strategy in ("B", "C"):
                choice = report["selections"][strategy][target]
                point = choice["selected"]
                selected[target][strategy] = {
                    "status": choice["status"],
                    "point": describe(point, reviews[arm]) if point is not None else None,
                }
        arms[arm] = {
            "A": describe(report["baseline"], reviews[arm]),
            "selections": selected,
            "score_cutoffs_verified_for_zero_lexical_ablation": len(disabled),
        }

    if (
        reports["zh"]["generation_config"] != reports["en"]["generation_config"]
        or reports["zh"]["implementation_sha256"] != reports["en"]["implementation_sha256"]
        or [(r["question_id"], r["question"]) for r in joined["zh"]]
        != [(r["question_id"], r["question"]) for r in joined["en"]]
    ):
        raise ValueError("Paired arms must share questions, generator settings and replay code")

    transfer = {}
    for strategy in ("B", "C"):
        old = reports["zh"]["selections"][strategy]["0.25"]["selected"]
        if old is None:
            transfer[strategy] = None
            continue
        applied, _ = replay_policy(
            joined["en"],
            strategy=strategy,
            score_threshold=old["score_threshold"],
            lexical_threshold=old["lexical_threshold"],
        )
        transfer[strategy] = describe(applied, reviews["en"])
    chosen = reports["en"]["selections"]["C"]["0.5"]["selected"]
    ablation = None
    if chosen is not None:
        ablated, _ = replay_policy(
            joined["en"], strategy="C", score_threshold=chosen["score_threshold"], lexical_threshold=0
        )
        ablation = describe(ablated, reviews["en"])
    outcomes = {}
    for strategy in ("B", "C"):
        policy = reports["en"]["selections"][strategy]["0.5"]["selected"]
        if policy is not None:
            outcomes[strategy] = {e["question_id"]: e["allow_generation"] for e in policy["events"]}
    events = []
    for event in reports["en"]["baseline"]["events"]:
        qid = event["question_id"]
        original = reviews["en"][qid]["labels"]["behavior"]
        events.append(
            {
                "question_id": qid,
                "zh_cached_behavior": reviews["zh"][qid]["labels"]["behavior"],
                "en_cached_behavior": original,
                "en_gate_features": event["features"],
                "en_primary": {
                    s: original if admissions[qid] else "policy_refusal" for s, admissions in outcomes.items()
                },
            }
        )
    return {
        "dev_n": len(split),
        "dev_groups": len({v["group_id"] for v in split.values()}),
        "new_generation_calls": 0,
        "gate_question": "original Chinese question in both arms",
        "replay_sha256": {"zh": file_hash(ZH_REPLAY), "en": file_hash(english_replay)},
        "arms": arms,
        "en_at_frozen_zh_25_percent_thresholds": transfer,
        "en_primary_C_at_same_score_with_lexical_disabled": ablation,
        "en_primary_events": events,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--english-replay", type=Path, default=EN_REPLAY)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.english_replay)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
