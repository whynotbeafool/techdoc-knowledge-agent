"""Verify the two real development runs and aggregate their linked semantic reviews offline."""

import argparse
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation.collection import digest  # noqa: E402
from app.evaluation.selective import ATTEMPTS, and3, rate, selective_summary  # noqa: E402

from scripts.collect_paired_dev import BASE, OUT, RUN, prepare, run_manifest, verify_return  # noqa: E402
from scripts.compare_query_languages import DATASET, verify_hashes, write_json  # noqa: E402
from scripts.prepare_selective_dev import write_jsonl  # noqa: E402
from scripts.prepare_selective_requests import read_rows  # noqa: E402
from scripts.replay_selective import generation_config, join_inputs  # noqa: E402

QUALITY = ("correct", "complete", "supported")


def verify_passages(cache, review):
    span = review["response_span"]
    if not (
        0 <= span["start_char"] < span["end_char"] <= len(cache["response"])
        and cache["response"][span["start_char"] : span["end_char"]] == span["quote"]
    ):
        raise ValueError("Review excerpt differs from the recorded response")
    if not review["visible_passages"]:
        raise ValueError("Missing source for the response or the explained refusal")
    for passage in review["visible_passages"]:
        rank = passage["rank"]
        if type(rank) is not int or not 1 <= rank <= len(cache["chunks"]):
            raise ValueError("Cited passage lies outside the generator input")
        location = cache["retained_intervals"][rank - 1]
        text = cache["chunks"][rank - 1]["text"]
        start = passage["start_char"] - location["start_char"]
        end = passage["end_char"] - location["start_char"]
        path = "data/corpus/canonical/{document_id}/{revision}.txt".format(**location)
        if (
            location["chunk_id"] != passage["chunk_id"]
            or path != passage["path"]
            or not 0 <= start < end <= len(text)
            or text[start:end] != passage["quote"]
        ):
            raise ValueError("Review excerpt differs from the actual passage")


def arm_summary(cache, reviews):
    labels = [{"question_id": qid, **r["labels"]} for qid, r in reviews.items()]
    attempts = [r for r in labels if r["behavior"] in ATTEMPTS]
    usage = [r["usage"] for r in cache.values()]
    return {
        "summary": selective_summary(labels),
        "behaviors": dict(Counter(r["behavior"] for r in labels)),
        "quality_among_attempts": {
            k: rate([r[k] for r in attempts], [True] * len(attempts)) for k in QUALITY
        },
        "actual_calls": sum(r["request_count"] for r in cache.values()),
        "finish_reasons": dict(Counter(r["finish_reason"] for r in cache.values())),
        "returned_models": sorted({r["model"] for r in cache.values()}),
        "provider_tokens": {k: sum(v[k] for v in usage) for k in ("input_tokens", "output_tokens")},
        "cost_cny_peak_uncached_estimate": str(sum(Decimal(r["cost_estimate"]) for r in cache.values())),
    }


def compare(output_dir):
    if output_dir.exists():
        raise ValueError("Choose a new comparison output directory")
    inputs, config = prepare()
    if run_manifest(inputs, config) != json.loads((OUT / "run-manifest.json").read_bytes()):
        raise ValueError("Run differs from the pre-generation manifest")
    verify_hashes(ROOT, json.loads((DATASET / "LOCK.json").read_bytes())["sha256"])
    questions = read_rows(DATASET / "questions.jsonl")
    split = read_rows(BASE / "requests/split.jsonl")
    dirs = {"zh": BASE / "generation", "en": OUT}
    caches = {arm: read_rows(d / "cache-21.jsonl") for arm, d in dirs.items()}
    reviews = {arm: read_rows(d / "response-review.jsonl") for arm, d in dirs.items()}
    contexts = {
        "zh": read_rows(BASE / "context-review.jsonl"),
        "en": read_rows(RUN / "en-context-review.jsonl"),
    }
    for arm in dirs:
        join_inputs(caches[arm], reviews[arm], split)
    if generation_config(caches["zh"]) != generation_config(caches["en"]):
        raise ValueError("Observed or requested generator configuration differs between arms")
    if list(reviews["en"]) != list(reviews["zh"]):
        raise ValueError("Expected the fixed randomized review order")
    first = next(iter(inputs))
    if read_rows(OUT / "cache-01.jsonl") != {first: caches["en"][first]}:
        raise ValueError("Final cache differs from the verified first observation")

    rows = []
    transitions = {k: [] for k in ("gained_valid", "lost_valid", "valid_both", "invalid_both", "unknown")}
    behavior_changes = {}
    for qid, (request, check) in inputs.items():
        en = caches["en"][qid]
        verify_return(en, check, config)
        if (
            en["request_count"] != 1
            or en["draft_request_sha256"] != digest(request)
            or en["request_key"] != digest({"request": request, "config": config, "token_check": check})
            or any(en[k] != request[k] for k in ("question", "prompt", "chunks", "retained_intervals"))
        ):
            raise ValueError(f"Response is not bound to the frozen single attempt for {qid}")
        verify_passages(en, reviews["en"][qid])
        gold = questions[qid]
        row = {
            "question_id": qid,
            "question": gold["question"],
            "group_id": split[qid]["group_id"],
            "required_facts": gold["required_facts"],
            "corpus_supported": gold["corpus_supported"],
        }
        for arm in dirs:
            cache, review, context = caches[arm][qid], reviews[arm][qid], contexts[arm][qid]
            labels = review["labels"]
            if (
                cache["question"] != gold["question"]
                or labels["corpus_supported"] != gold["corpus_supported"]
                or labels["context_sufficient"] != context["context_sufficient"]
                or digest(context) != review["pre_generation_review_sha256"]
                or review["expected_behavior"] != reviews["zh"][qid]["expected_behavior"]
            ):
                raise ValueError(f"Question, target or pre-generation context judgment changed for {qid}")
            behavior = labels["behavior"]
            attempted = None if behavior is None else behavior in ATTEMPTS
            if labels["execution_status"] == "system_error":
                attempted = False
            valid = and3(attempted, *(labels[k] for k in QUALITY))
            row[arm] = {
                "response": cache["response"],
                "response_sha256": review["response_sha256"],
                **labels,
                "valid_substantive_answer": valid,
                "rationale": review["rationale"],
            }
        if row["corpus_supported"]:
            transition = {
                (True, True): "valid_both",
                (True, False): "lost_valid",
                (False, True): "gained_valid",
                (False, False): "invalid_both",
            }.get(tuple(row[a]["valid_substantive_answer"] for a in dirs), "unknown")
            transitions[transition].append(qid)
        change = f"{row['zh']['behavior']} -> {row['en']['behavior']}"
        behavior_changes.setdefault(change, []).append(qid)
        rows.append(row)
    summary = {
        "scope": "exposed AI-reviewed paired development observations; one response per question and arm",
        "n": len(rows),
        "corpus_supported": sum(r["corpus_supported"] for r in rows),
        "arms": {a: arm_summary(caches[a], reviews[a]) for a in dirs},
        "valid_transitions_on_supported": transitions,
        "paired_behaviors_on_all": behavior_changes,
        "corpus_unsupported_questions": [r["question_id"] for r in rows if not r["corpus_supported"]],
    }
    output_dir.mkdir(parents=True)
    write_jsonl(output_dir / "paired-answers.jsonl", rows)
    write_json(output_dir / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    compare(parser.parse_args().output_dir)
