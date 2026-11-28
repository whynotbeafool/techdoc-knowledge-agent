"""Verify the reviewed question freeze against its recorded source and artifact hashes."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.evaluation.grouping import build_groups  # noqa: E402

DIRECTORY = ROOT / "research/reviewed-24-v1"


def main():
    lock = json.loads((DIRECTORY / "LOCK.json").read_text(encoding="utf-8"))
    for name, expected in lock["sha256"].items():
        actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Reviewed batch hash mismatch: {name}")
    def rows(path):
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    reviewed = rows(DIRECTORY / "questions.jsonl")
    previous = rows(ROOT / "research/next-dataset-20261129-v2/group-input.jsonl")
    legacy = [r for r in previous if r["prior_group_id"] == "legacy-exposed-30"]
    manifest = json.loads((DIRECTORY / "split.json").read_text(encoding="utf-8"))
    if build_groups(legacy + reviewed) != manifest or len(reviewed) != 24:
        raise ValueError("Reviewed membership or assignment differs")
    for row in reviewed:
        evidence = [span for group in row["evidence_groups"] for span in group]
        if not row["corpus_supported"]:
            evidence.append(row["absence_audit"]["nearest_passage"])
        for span in evidence:
            raw = (ROOT / span["path"]).read_bytes()
            text = raw.decode("utf-8")
            if not 0 <= span["start_char"] < span["end_char"] <= len(text):
                raise ValueError(f"Invalid evidence offset: {row['question_id']}")
            if text[span["start_char"]:span["end_char"]] != span["quote"]:
                raise ValueError(f"Evidence quote mismatch: {row['question_id']}")
    print(f"Verified {len(lock['sha256'])} files for {lock['batch_id']}")


if __name__ == "__main__":
    main()
