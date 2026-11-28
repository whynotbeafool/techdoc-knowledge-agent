import hashlib
import json
import shutil
from pathlib import Path

import pytest

from scripts.validate_candidate_batch import validate_batch

ROOT = Path(__file__).resolve().parent.parent
BATCH = ROOT / "research/next-dataset-20261129"


def test_archived_candidate_evidence_and_group_propagation():
    result = validate_batch(BATCH)
    assert result["candidate_count"] == 20
    assert result["legacy_linked_candidates"] == ["next015", "next019", "next020"]
    assert len(set(result["prospective_review_order"])) == 20


@pytest.mark.parametrize("mutation", ["quote", "path", "coordinates", "missing_candidate"])
def test_rejects_tampering_even_when_group_graph_unchanged(tmp_path, mutation):
    target = tmp_path / "batch"
    shutil.copytree(BATCH, target)
    path = target / "candidates.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if mutation == "missing_candidate":
        rows.pop()
    else:
        evidence = rows[0]["evidence_groups"][0][0]
        if mutation == "quote":
            evidence["quote"] += "fabricated"
        elif mutation == "path":
            evidence["path"] = "../outside.txt"
        else:
            evidence["start_char"] = -1
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    if mutation != "missing_candidate":
        graph = target / "group-input.jsonl"
        provenance = [json.loads(line) for line in graph.read_text(encoding="utf-8").splitlines()]
        provenance = [rows[0] if r["question_id"] == rows[0]["question_id"] else r for r in provenance]
        graph.write_text("\n".join(json.dumps(row) for row in provenance), encoding="utf-8")
        manifest_path = target / "provisional-groups.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["source_sha256"] = hashlib.sha256(graph.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError):
        validate_batch(target)
