import json
import subprocess
import sys

from scripts.compare_dev_replays import EN, EN_REPLAY, ROOT, SPLIT, compare, file_hash


def test_english_replay_and_paired_metrics_reproduce_offline(tmp_path):
    lock = json.loads((EN / "replay/LOCK.json").read_bytes())
    for name, expected in lock["sha256"].items():
        assert file_hash(ROOT / name) == expected
    rebuilt = tmp_path / "en-replay.json"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/replay_selective.py"),
            "--mode",
            "dev",
            "--cache",
            str(EN / "generation/cache-21.jsonl"),
            "--reviews",
            str(EN / "generation/response-review.jsonl"),
            "--split",
            str(SPLIT),
            "--output",
            str(rebuilt),
        ],
        check=True,
    )
    assert rebuilt.read_bytes() == EN_REPLAY.read_bytes()
    result = compare(rebuilt)
    assert result == json.loads((EN / "replay/comparison.json").read_bytes())
    # A gate admission can reuse a generator refusal. Only substantive responses count toward 50%.
    for strategy in ("B", "C"):
        point = result["arms"]["en"]["selections"]["0.5"][strategy]["point"]
        outcomes = [q["en_primary"][strategy] for q in result["en_primary_events"]]
        assert point["generation_call_n"] == len(outcomes) - outcomes.count("policy_refusal")
        attempts = sum(outcome in {"answer", "partial", "correction"} for outcome in outcomes)
        assert point["answer_coverage"]["numerator"] == attempts
        assert point["selective_risk"]["denominator"] == attempts
