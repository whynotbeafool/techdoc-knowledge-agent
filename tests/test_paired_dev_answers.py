import json

import pytest

from scripts.collect_paired_dev import OUT, ROOT
from scripts.compare_paired_answers import compare, verify_passages
from scripts.compare_query_languages import verify_hashes
from scripts.prepare_selective_requests import read_rows


def test_real_dev_responses_reproduce_the_paired_report_offline(tmp_path):
    lock = json.loads((OUT / "LOCK.json").read_bytes())
    verify_hashes(ROOT, lock["sha256"])
    rebuilt = tmp_path / "comparison"
    compare(rebuilt)
    for name in ("summary.json", "paired-answers.jsonl"):
        assert (rebuilt / name).read_bytes() == (OUT / "comparison" / name).read_bytes()


def test_review_cannot_use_a_correct_quote_from_another_rank():
    qid = "next021"
    review = read_rows(OUT / "response-review.jsonl")[qid]
    response = read_rows(OUT / "cache-21.jsonl")[qid]
    verify_passages(response, review)
    review["visible_passages"][0]["rank"] = 1  # The CPU/RAM evidence is in passage 2.
    with pytest.raises(ValueError, match="actual passage"):
        verify_passages(response, review)
