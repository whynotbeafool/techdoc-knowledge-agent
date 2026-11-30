import json

from scripts.compare_query_languages import ROOT, run, verify_hashes
from scripts.prepare_selective_requests import read_rows, verify_ranked_context
from scripts.score_query_languages import group_coverage, score

ARCHIVE = ROOT / "results/selective/query-language-dev-v1"


def test_rebuild_dev_pair_and_replay_semantic_review(tmp_path):
    verify_hashes(ROOT, json.loads((ARCHIVE / "LOCK.json").read_bytes())["sha256"])
    rebuilt = tmp_path / "retrieval"
    run(rebuilt)
    expected = read_rows(ARCHIVE / "paired-rankings.jsonl")
    actual = read_rows(rebuilt / "paired-rankings.jsonl")
    assert expected.keys() == actual.keys()
    for qid, row in actual.items():
        for arm in ("zh", "en"):
            verify_ranked_context(row[arm]["top5"], expected[qid][arm]["top5"])
    packets = read_rows(rebuilt / "en-messages.jsonl")
    assert packets == read_rows(ARCHIVE / "en-messages.jsonl")
    for qid, packet in packets.items():
        assert packet["messages"][-1]["content"].endswith("\n\n问题：" + expected[qid]["question"])

    assessment = tmp_path / "assessment"
    summary = score(rebuilt, ARCHIVE / "en-context-review.jsonl", assessment)
    saved = json.loads((ARCHIVE / "assessment/summary.json").read_bytes())
    # The archive also contains tokenizer measurements; this offline rebuild needs no model download.
    for result in (summary, saved):
        result["inputs_sha256"].pop("rank_manifest")
    assert summary == saved
    name = "paired-evidence.jsonl"
    assert read_rows(assessment / name) == read_rows(ARCHIVE / "assessment" / name)


def test_selected_alternatives_do_not_pool_partial_hits_or_cross_revisions():
    path = "data/corpus/canonical/doc/v1.txt"
    alternatives = [
        {"path": path, "start_char": 0, "end_char": 3, "quote": "ABC"},
        {"path": path, "start_char": 10, "end_char": 13, "quote": "D E"},
    ]

    def chunk(left, right, rev="v1"):
        return dict(document_id="doc", revision=rev, start_char=left, end_char=right)

    ranking = [chunk(0, 1), chunk(12, 13), chunk(0, 13, "v2")]
    result = group_coverage([alternatives], ranking)
    assert result["groups"][0]["contact_ranks"] == [1, 2]
    assert result["complete_any"] and not result["complete_nonspace"]
    assert group_coverage([alternatives], ranking + [chunk(10, 11)])["complete_nonspace"]
    assert not group_coverage(
        [alternatives, [{"path": path, "start_char": 20, "end_char": 21, "quote": "Q"}]], ranking
    )["complete_any"]
    assert group_coverage([], ranking)["complete_any"] is None
