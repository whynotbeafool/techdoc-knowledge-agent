import json

from scripts import check_dev_gate_groups
from scripts.check_gate_language import EN, ROOT, evaluate, file_hash, load_gate_inputs


def test_wording_ablation_reuses_frozen_inputs_and_outputs():
    output = EN / "gate-language"
    for name, checksum in json.loads((output / "LOCK.json").read_bytes())["sha256"].items():
        assert file_hash(ROOT / name) == checksum
    assert evaluate() == json.loads((output / "ablation.json").read_bytes())


def test_each_gate_view_fits_without_the_group_it_evaluates(monkeypatch):
    original, translated, _, _ = load_gate_inputs()
    expected = json.loads((EN / "gate-language/group-check.json").read_bytes())
    fit = check_dev_gate_groups.replay_development
    training_ids = []

    def record_fit(rows):
        training_ids.append({r["question_id"] for r in rows})
        return fit(rows)

    monkeypatch.setattr(check_dev_gate_groups, "replay_development", record_fit)
    report = check_dev_gate_groups.evaluate_groups(original, translated)
    assert report == expected
    ids = {row["question_id"] for row in original}
    covered = []
    assert len(training_ids) == 2 * len(report["folds"])
    for fold, zh_fit, en_fit in zip(report["folds"], training_ids[::2], training_ids[1::2], strict=True):
        omitted = {r["question_id"] for r in original if r["group_id"] == fold["omitted_group"]}
        assert set(fold["omitted_ids"]) == omitted
        assert zh_fit == en_fit == ids - omitted == set(fold["training_ids"])
        covered.extend(omitted)
    assert sorted(covered) == sorted(ids)
