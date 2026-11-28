"""Validate prospective evidence and provenance without retrieval or generation."""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app.evaluation.grouping import build_groups  # noqa: E402


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate_batch(directory, root=ROOT):
    candidates = read_jsonl(directory / "candidates.jsonl")
    provenance = read_jsonl(directory / "group-input.jsonl")
    manifest = json.loads((directory / "provisional-groups.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256((directory / "group-input.jsonl").read_bytes()).hexdigest()
    if manifest["source_sha256"] != digest or manifest["records"] != build_groups(provenance):
        raise ValueError("Group manifest differs from its bound provenance")
    if manifest["status"] != "provisional_not_evaluation_frozen":
        raise ValueError("This validator does not authorize evaluation freezing")
    active = json.loads((root / "data/corpus/active-revisions.json").read_text(encoding="utf-8"))
    allowed = {
        f"data/corpus/canonical/{r['document_id']}/{r['revision']}.txt" for r in active["documents"]
    }
    legacy_ids = {f"q{i:03d}" for i in range(1, 31)}
    indexed = {r["question_id"]: r for r in provenance}
    if not legacy_ids.issubset(indexed):
        raise ValueError("Include all legacy provenance rows")
    seen = set()
    sources = Counter()
    for row in candidates:
        qid = row["question_id"]
        if qid in seen or qid in legacy_ids or row != indexed.get(qid):
            raise ValueError("Candidate identity or copied provenance mismatch")
        seen.add(qid)
        if row["status"] != "candidate_not_evaluation_frozen":
            raise ValueError("Candidate status must remain provisional")
        for field in ("question", "reference_answer", "review_status"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError("Missing candidate content or review status")
        if not row["required_facts"] or any(not isinstance(f, str) or not f.strip()
                                             for f in row["required_facts"]):
            raise ValueError("Necessary facts required")
        unsupported = row["question_type"] == "unanswerable"
        if unsupported:
            if row["corpus_supported"] is not False or row["expected_behavior"] != "refusal":
                raise ValueError("Unsupported questions require explicit refusal labels")
            audit = row["absence_audit"]
            if set(audit["corpus_sha256"]) != allowed or not audit["terms"] or not audit["finding"]:
                raise ValueError("Missing full-corpus absence audit")
            for path in allowed:
                raw = (root / path).read_bytes()
                if hashlib.sha256(raw).hexdigest() != audit["corpus_sha256"][path]:
                    raise ValueError("Changed absence audit source")
                for term in audit["terms"]:
                    if raw.decode("utf-8").casefold().count(term.casefold()) != audit["counts"][path][term]:
                        raise ValueError("Absence audit search count mismatch")
        elif row["corpus_supported"] is not True or row["expected_behavior"] not in {"answer", "correction"}:
            raise ValueError("Evidence-backed candidates require answer or correction")
        legacy_parents = [qid for qid in row["parent_question_ids"] if qid in legacy_ids]
        overlap = row["legacy_overlap_review"]
        if (set(overlap["compared_question_ids"]) != legacy_ids
                or overlap["linked_question_ids"] != legacy_parents
                or not overlap["rationale"].strip()):
            raise ValueError("Incomplete legacy overlap review")
        groups = row["evidence_groups"]
        if bool(groups) == unsupported or any(not group for group in groups):
            raise ValueError("Nonempty necessary evidence groups required")
        if row["question_type"] == "multi_evidence" and len(groups) < 2:
            raise ValueError("Multiple necessary evidence groups required")
        documents = set()
        for group in groups:
            for evidence in group:
                path = evidence["path"]
                if path not in allowed:
                    raise ValueError("Evidence must reference an active canonical revision")
                raw = (root / path).read_bytes()
                text = raw.decode("utf-8")
                start, end = evidence["start_char"], evidence["end_char"]
                if (type(start) is not int or type(end) is not int
                        or not 0 <= start < end <= len(text)
                        or text[start:end] != evidence["quote"]
                        or hashlib.sha256(raw).hexdigest() != evidence["sha256"]):
                    raise ValueError("Invalid evidence coordinates, quote or source hash")
                documents.add(path)
        sources.update(documents)
    if not candidates or set(indexed) != seen | legacy_ids:
        raise ValueError("Unexpected or missing batch members")
    assignments = [r for r in manifest["records"] if r["question_id"] in seen]
    order = sorted(seen)
    random.Random(20261129).shuffle(order)
    return {
        "status": "structurally_valid_AI_candidates_not_formal_evaluation",
        "candidate_count": len(candidates),
        "candidate_group_count": len({r["group_id"] for r in assignments}),
        "candidate_split_counts": dict(Counter(r["split"] for r in assignments)),
        "candidate_source_counts": dict(sorted(sources.items())),
        "legacy_linked_candidates": [r["question_id"] for r in assignments
                                     if r["group_previously_exposed"]],
        "prospective_review_order_seed": 20261129,
        "prospective_review_order": order,
        "limitations": ["Semantic correctness and independence are not certified by this validator.",
                        "Review order is prospective; it does not prove past randomization or blinding.",
                        *(["No unsupported or multi-evidence candidates in this batch."]
                          if all(r["question_type"] not in {"unanswerable", "multi_evidence"}
                                 for r in candidates) else [])],
        "input_sha256": {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                         for name in ("candidates.jsonl", "group-input.jsonl", "provisional-groups.json")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate_batch(args.batch)
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
