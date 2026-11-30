"""Join the paired Top-5 rankings with frozen facts and separately supplied context reviews."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation.coverage import span_coverage  # noqa: E402

from scripts.compare_query_languages import (  # noqa: E402
    BASE,
    DATASET,
    DESIGN,
    make_index,
    pack,
    verify_hashes,
    write_json,
)
from scripts.prepare_selective_dev import write_jsonl  # noqa: E402
from scripts.prepare_selective_requests import content_hash, read_rows, sha  # noqa: E402


def source_path(chunk):
    return "data/corpus/canonical/{document_id}/{revision}.txt".format(**chunk)


def group_coverage(groups, ranked):
    """OR across selected alternatives within a group, AND across necessary groups."""
    measured = []
    for alternatives in groups:
        contact_ranks = set()
        fractions = []
        for span in alternatives:
            intervals = []
            for rank, chunk in enumerate(ranked, 1):
                if source_path(chunk) != span["path"]:
                    continue
                left, right = chunk["start_char"], chunk["end_char"]
                intervals.append((left, right))
                if left < span["end_char"] and right > span["start_char"]:
                    contact_ranks.add(rank)
            fraction = span_coverage(span["quote"], span["start_char"], intervals)["nonspace_fraction"]
            if fraction is None:
                raise ValueError("All reviewed positive spans must contain non-whitespace text")
            fractions.append(fraction)
        measured.append({"contact_ranks": sorted(contact_ranks), "best_nonspace_fraction": max(fractions)})
    return {
        "groups": measured,
        "complete_any": all(g["contact_ranks"] for g in measured) if measured else None,
        "complete_nonspace": all(g["best_nonspace_fraction"] == 1 for g in measured) if measured else None,
    }


def check_english_review(review, english, question, messages, chunks):
    ranked = [{**c, "text": chunks[c["chunk_id"]].text} for c in english["top5"]]
    if (
        pack(question, ranked) != messages
        or content_hash(messages) != english["messages_sha256"]
        or review["messages_sha256"] != english["messages_sha256"]
    ):
        raise ValueError("Review does not apply to the packed English-retrieval context")
    sufficient = review["context_sufficient"]
    if sufficient is not None and type(sufficient) is not bool:
        raise ValueError("Expected true, false or unknown for sufficiency")
    if sufficient is True and (not review["passages"] or review["missing_facts"]):
        raise ValueError("Sufficient review needs supporting text for all facts")
    if sufficient is False and not review["missing_facts"]:
        raise ValueError("Insufficient review needs a missing fact")
    for evidence in review["passages"]:
        rank = evidence["rank"]
        if type(rank) is not int or not 1 <= rank <= len(ranked):
            raise ValueError("Cited passage is outside Top-5")
        c = ranked[rank - 1]
        left, right = evidence["start_char"], evidence["end_char"]
        if (
            c["chunk_id"] != evidence["chunk_id"]
            or source_path(c) != evidence["path"]
            or not c["start_char"] <= left < right <= c["end_char"]
            or c["text"][left - c["start_char"] : right - c["start_char"]] != evidence["quote"]
        ):
            raise ValueError("Review quote does not match the cited generator-visible passage")


def locate_misses(index, query, groups, top5):
    """Post-hoc localization only. Out-of-budget text never enters the reviewed packet."""
    ranked = index.query_chunks(query, top_k=len(index.chunks))
    if [c["chunk_id"] for c in ranked[:5]] != [c["chunk_id"] for c in top5]:
        raise ValueError("Diagnostic ranking changed the first five positions")
    result = []
    for number, alternatives in enumerate(groups, 1):
        for rank, chunk in enumerate(ranked, 1):
            if any(
                source_path(chunk) == s["path"]
                and chunk["end_char"] > s["start_char"]
                and chunk["start_char"] < s["end_char"]
                for s in alternatives
            ):
                result.append(
                    {
                        "group": number,
                        "first_contact_rank": rank,
                        "chunk_id": chunk["chunk_id"],
                        "page": chunk["page"],
                        "full_nonspace_in_first_contact": group_coverage([alternatives], [chunk])[
                            "complete_nonspace"
                        ],
                    }
                )
                break
    return result


def score(run_dir, review_path, output_dir):
    if output_dir.exists():
        raise ValueError("Choose a new assessment directory")
    verify_hashes(ROOT, json.loads((DESIGN / "LOCK.json").read_bytes())["sha256"])
    verify_hashes(ROOT, json.loads((BASE / "LOCK.json").read_bytes())["sha256"])
    dataset_lock = json.loads((DATASET / "LOCK.json").read_bytes())
    verify_hashes(ROOT, dataset_lock["sha256"])
    manifest = json.loads((run_dir / "rank-manifest.json").read_bytes())
    if manifest["design_lock_sha256"] != sha((DESIGN / "LOCK.json").read_bytes()):
        raise ValueError("Rankings do not match this query design")
    verify_hashes(run_dir, manifest["sha256"])
    pairs = read_rows(run_dir / "paired-rankings.jsonl")
    messages = read_rows(run_dir / "en-messages.jsonl")
    reviews = read_rows(review_path)
    previous = read_rows(BASE / "context-review.jsonl")
    expected = read_rows(BASE / "features/public-questions.jsonl")
    if any(t.keys() != expected.keys() for t in (pairs, messages, reviews, previous)):
        raise ValueError("Score exactly the 21 locked development questions")
    gold = read_rows(DATASET / "questions.jsonl")
    index, _ = make_index()
    chunks = {c.chunk_id: c for c in index.chunks}
    details = []
    for qid, pair in pairs.items():
        qa = gold[qid]
        zh, en = previous[qid], reviews[qid]
        if (
            qa["question"] != pair["question"]
            or zh["question_sha256"] != content_hash(qa)
            or zh["corpus_supported"] != qa["corpus_supported"]
        ):
            raise ValueError("Question scope differs from frozen control")
        check_english_review(en, pair["en"], qa["question"], messages[qid]["messages"], chunks)
        if not qa["corpus_supported"] and en["context_sufficient"] is True:
            raise ValueError("Corpus-unsupported question marked sufficient")
        row = {
            "question_id": qid,
            "corpus_supported": qa["corpus_supported"],
            "required_facts": qa["required_facts"],
            "zh_sufficient": zh["context_sufficient"],
            "en_sufficient": en["context_sufficient"],
            "zh_reason": zh["rationale"],
            "en_reason": en["rationale"],
        }
        for arm in ("zh", "en"):
            row[arm] = group_coverage(qa["evidence_groups"], pair[arm]["top5"])
        if qa["corpus_supported"] and en["context_sufficient"] is False and not row["en"]["complete_any"]:
            row["posthoc_full_ranking"] = locate_misses(
                index, pair["en"]["retrieval_query"], qa["evidence_groups"], pair["en"]["top5"]
            )
        details.append(row)

    positive = [r for r in details if r["corpus_supported"]]
    changes = {}
    for key, before, after in (
        ("gain", False, True),
        ("loss", True, False),
        ("both_sufficient", True, True),
        ("both_insufficient", False, False),
    ):
        changes[key] = [
            r["question_id"] for r in positive if r["zh_sufficient"] is before and r["en_sufficient"] is after
        ]
    changes["unknown"] = [
        r["question_id"] for r in positive if None in (r["zh_sufficient"], r["en_sufficient"])
    ]
    summary = {
        "scheduled_dev": len(details),
        "corpus_supported": len(positive),
        "no_positive_evidence_groups": [r["question_id"] for r in details if not r["corpus_supported"]],
        "sufficiency_paired_on_supported": changes,
        "sufficient_on_supported": {
            a: sum(r[f"{a}_sufficient"] is True for r in positive) for a in ("zh", "en")
        },
        "complete_selected_groups_on_supported": {
            a: {m: sum(r[a][m] for r in positive) for m in ("complete_any", "complete_nonspace")}
            for a in ("zh", "en")
        },
        "empty_queries": {
            a: [qid for qid, r in pairs.items() if not r[a]["query_terms"]] for a in ("zh", "en")
        },
        "remote_calls": 0,
        "context_review_scope": "exploratory AI, baseline-exposed, development only",
        "inputs_sha256": {
            "rank_manifest": sha((run_dir / "rank-manifest.json").read_bytes()),
            "en_context_review": sha(review_path.read_bytes()),
            "zh_context_review": sha((BASE / "context-review.jsonl").read_bytes()),
            "dataset_lock": sha((DATASET / "LOCK.json").read_bytes()),
        },
    }
    output_dir.mkdir(parents=True)
    write_jsonl(output_dir / "paired-evidence.jsonl", details)
    write_json(output_dir / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--en-review", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(score(args.run_dir, args.en_review, args.output_dir), ensure_ascii=False, indent=2))
