import json

from scripts.assess_dev_context_windows import assess
from scripts.compare_dev_context_windows import EN, run
from scripts.prepare_selective_requests import read_rows


def test_windows_reproduce_packed_messages_and_evidence_without_tokenizer(tmp_path):
    archive = EN / "context-window"
    rebuilt = tmp_path / "packets"
    run(rebuilt)
    actual = read_rows(rebuilt / "packets.jsonl")
    expected = read_rows(archive / "packets.jsonl")
    for row in expected.values():
        for packet in row["arms"].values():
            packet["input_tokens"] = None
    assert actual == expected
    review = archive / "context-review.jsonl"
    result = json.loads((archive / "assessment.json").read_bytes())
    assert assess(archive, review) == result
    for arm in result["summary"].values():
        arm["tokens"] = None
    assert assess(rebuilt, review) == result
