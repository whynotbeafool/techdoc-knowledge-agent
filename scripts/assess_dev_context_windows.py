"""Verify visible-passage reviews and compare evidence coverage in three frozen development windows."""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.compare_dev_context_windows import ARM_NAMES, CHUNK_FIELDS, EN  # noqa: E402
from scripts.compare_query_languages import (  # noqa: E402
    BASE,
    DATASET,
    make_index,
    pack,
    verify_hashes,
    write_json,
)
from scripts.prepare_selective_requests import content_hash, read_rows  # noqa: E402
from scripts.score_query_languages import group_coverage, source_path  # noqa: E402


def dev_facts(previous):
    # The frozen JSONL stores the ID first. Decode only records in the development manifest.
    facts = {}
    with (DATASET / "questions.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            match = re.match(r'^\s*\{\s*"question_id"\s*:\s*"([^"]+)"', line)
            if match is None:
                raise ValueError("Expected an ID-prefixed frozen question")
            qid = match[1]
            if qid in previous:
                qa = json.loads(line)
                if qid in facts or content_hash(qa) != previous[qid]["question_sha256"]:
                    raise ValueError(f"Development question differs from frozen scope: {qid}")
                facts[qid] = qa
    if facts.keys() != previous.keys():
        raise ValueError("Missing development facts")
    return facts


def verify_review(question, packet, review, canonical):
    ranked = packet["chunks"]
    passages = []
    for metadata in ranked:
        chunk = canonical[metadata["chunk_id"]]
        if any(metadata[key] != getattr(chunk, key) for key in CHUNK_FIELDS):
            raise ValueError("Packet coordinates or source differ from the canonical chunk")
        passages.append({**metadata, "text": chunk.text})
    if (
        pack(question, passages) != packet["messages"]
        or content_hash(packet["messages"]) != packet["messages_sha256"]
        or review["messages_sha256"] != packet["messages_sha256"]
    ):
        raise ValueError("Review does not refer to the actual generator-visible packet")
    sufficient = review["context_sufficient"]
    if (
        type(sufficient) is not bool
        or sufficient == bool(review["missing_facts"])
        or not review["passages"]
        or not review["rationale"].strip()
    ):
        raise ValueError("Expected a resolved review with rationale and supporting or nearest passages")
    for evidence in review["passages"]:
        pos = evidence["rank"]
        if type(pos) is not int or not 1 <= pos <= len(passages):
            raise ValueError("Evidence is outside the visible context window")
        passage = passages[pos - 1]
        left = evidence["start_char"] - passage["start_char"]
        right = evidence["end_char"] - passage["start_char"]
        if (
            evidence["chunk_id"] != passage["chunk_id"]
            or evidence["path"] != source_path(passage)
            or not 0 <= left < right <= len(passage["text"])
            or passage["text"][left:right] != evidence["quote"]
        ):
            raise ValueError("Evidence quote does not match the indicated visible passage")


def assess(packet_dir, review_file):
    manifest = json.loads((packet_dir / "manifest.json").read_bytes())
    verify_hashes(packet_dir, manifest["sha256"])
    verify_hashes(ROOT, manifest["inputs_sha256"])
    frozen = json.loads((EN / "LOCK.json").read_bytes())["sha256"]
    reference_files = [EN / "en-context-review.jsonl", EN / "assessment/paired-evidence.jsonl"]
    verify_hashes(
        ROOT,
        {p.relative_to(ROOT).as_posix(): frozen[p.relative_to(ROOT).as_posix()] for p in reference_files},
    )
    control, old_metrics = map(read_rows, reference_files)
    previous = read_rows(BASE / "context-review.jsonl")
    packets, reviews = read_rows(packet_dir / "packets.jsonl"), read_rows(review_file)
    if len(packets) != 21 or any(
        t.keys() != packets.keys() for t in (control, old_metrics, previous, reviews)
    ):
        raise ValueError("Expected the same 21 development questions in all inputs")
    facts = dev_facts(previous)
    index, _ = make_index()
    canonical = {c.chunk_id: c for c in index.chunks}
    details = {}
    for qid, row in packets.items():
        qa = facts[qid]
        if (
            row["question"] != qa["question"]
            or set(row["arms"]) != set(ARM_NAMES)
            or set(reviews[qid]["arms"]) != set(ARM_NAMES) - {"top5"}
        ):
            raise ValueError("Question text or context-window conditions differ")
        detail = {"corpus_supported": qa["corpus_supported"], "arms": {}}
        for name in ARM_NAMES:
            packet = row["arms"][name]
            review = control[qid] if name == "top5" else reviews[qid]["arms"][name]
            verify_review(qa["question"], packet, review, canonical)
            if not qa["corpus_supported"] and review["context_sufficient"]:
                raise ValueError("Corpus-unsupported target judged answerable")
            coverage = group_coverage(qa["evidence_groups"], packet["chunks"])
            if name == "top5" and (
                coverage != old_metrics[qid]["en"]
                or review["context_sufficient"] != old_metrics[qid]["en_sufficient"]
            ):
                raise ValueError("Control does not reproduce frozen geometry and semantic judgments")
            detail["arms"][name] = {
                "sufficient": review["context_sufficient"],
                "coverage": coverage,
                "same_messages_as_top5": packet["messages_sha256"] == row["arms"]["top5"]["messages_sha256"],
            }
        details[qid] = detail
    positive = {k: v["arms"] for k, v in details.items() if v["corpus_supported"]}
    summary = {}
    for arm in ARM_NAMES:

        def transitions(before, after):
            return [
                q
                for q, v in positive.items()
                if v["top5"]["sufficient"] == before and v[arm]["sufficient"] == after
            ]

        summary[arm] = {
            "sufficient": sum(v[arm]["sufficient"] for v in positive.values()),
            "all_groups_touched": sum(v[arm]["coverage"]["complete_any"] for v in positive.values()),
            "all_groups_nonspace_covered": sum(
                v[arm]["coverage"]["complete_nonspace"] for v in positive.values()
            ),
            "gains": transitions(False, True),
            "losses": transitions(True, False),
            "still_insufficient": transitions(False, False),
            "identical_messages": sum(v["arms"][arm]["same_messages_as_top5"] for v in details.values()),
            "tokens": manifest["input_tokens"].get(arm),
        }
    return {
        "dev_n": len(details),
        "corpus_supported_n": len(positive),
        "corpus_unsupported_ids": [q for q in details if q not in positive],
        "new_generation_calls": 0,
        "formal_test_questions_evaluated": 0,
        "summary": summary,
        "by_question": details,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet-dir", type=Path, required=True)
    parser.add_argument("--reviews", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = assess(args.packet_dir, args.reviews)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, result)
