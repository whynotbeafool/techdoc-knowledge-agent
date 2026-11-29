"""Collect the approved 21 frozen dev requests using one persistent budget journal."""

import argparse
import hashlib
import json
import os

from collect_selective_pilot import ROOT, DeepSeekTransport, ResponseCollector, digest, read_rows

BATCH = ROOT / "results/selective/reviewed-dev-v1"
RUN = BATCH / "generation"
JOURNAL = ROOT / ".venv/reviewed-dev-v1/run.sqlite"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    lock = json.loads((BATCH / "LOCK.json").read_bytes())
    for name, expected in lock["sha256"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Changed pre-generation input")
    requests = read_rows(BATCH / "requests/requests.jsonl")
    checks = read_rows(BATCH / "tokens.jsonl")
    reviews = read_rows(BATCH / "context-review.jsonl")
    if len(requests) != 21 or requests.keys() != reviews.keys() or requests.keys() != checks.keys():
        raise ValueError("Dev batch membership mismatch")
    for qid, request in requests.items():
        if any(record[qid]["request_sha256"] != digest(request) for record in (checks, reviews)):
            raise ValueError("Request binding mismatch")
    config = dict(provider="deepseek", requested_model="deepseek-flash", endpoint="https://api.deepseek.com",
                  approval_reference="user-approved-reviewed-dev-21-CNY0.30", max_calls=21,
                  tokenizer_id=next(iter(checks.values()))["tokenizer_id"], max_input_tokens=4096,
                  max_output_tokens=512, temperature=0.2, thinking="disabled", currency="CNY",
                  input_price_per_million="2", output_price_per_million="8", cost_limit="0.30",
                  price_reference="https://api-docs.deepseek.com/zh-cn/quick_start/pricing/ 2026-11-29")
    if not args.execute:
        print("21 locked requests verified, no calls")
        return
    from dotenv import dotenv_values

    key = os.environ.get("DEEPSEEK_API_KEY") or dotenv_values(ROOT / ".env").get("DEEPSEEK_API_KEY")
    if not key:
        raise ValueError("Missing DeepSeek credential")
    binding = {"config": config, "lock_sha256": digest(lock)}
    manifest = RUN / "run-manifest.json"
    RUN.mkdir(exist_ok=True)
    if manifest.exists():
        if not JOURNAL.exists() or json.loads(manifest.read_bytes()) != binding:
            raise ValueError("Cannot resume without matching original journal and manifest")
    else:
        with manifest.open("x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(binding, indent=2) + "\n")
    transport = DeepSeekTransport(key)
    try:
        collector = ResponseCollector(JOURNAL, config, transport)
        with collector.connect() as db:
            previous = dict(db.execute("SELECT question_id,result_json FROM attempts"))
        for qid in requests:
            row = json.loads(previous[qid]) if qid in previous and previous[qid] else None
            if qid in previous and row is None:
                raise RuntimeError("Previous attempt unresolved")
            if row is None:
                row = collector.collect(requests[qid], checks[qid])
                print(qid, row["execution_status"], row["usage"], flush=True)
            if (row["execution_status"] != "ok" or row["model"] != "deepseek-flash"
                    or not row["usage"] or row["usage"]["input_tokens"] != checks[qid]["input_tokens"]
                    or row["usage"]["output_tokens"] > 512):
                raise RuntimeError(f"Inspect provider outcome for {qid} before continuing")
            if not previous:
                break
    finally:
        transport.close()
        if JOURNAL.exists() and 'collector' in locals():
            with collector.connect() as db:
                count = db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
            snapshot = RUN / f"cache-{count:02d}.jsonl"
            if count and not snapshot.exists():
                collector.export_cache(snapshot)


if __name__ == "__main__":
    main()
