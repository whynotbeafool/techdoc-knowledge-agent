"""Generate once per frozen English-retrieval packet. Default operation is offline."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from app.corpus import load_canonical_document  # noqa: E402
from app.evaluation.collection import ResponseCollector, digest  # noqa: E402
from app.evaluation.deepseek_transport import DeepSeekTransport  # noqa: E402

from scripts.compare_query_languages import BASE, pack, verify_hashes, write_json  # noqa: E402
from scripts.prepare_selective_requests import read_rows, sha  # noqa: E402

RUN = ROOT / "results/selective/query-language-dev-v1"
OUT = RUN / "generation"
JOURNAL = ROOT / ".venv/query-language-dev-v1/generation.sqlite"


def prepare():
    verify_hashes(ROOT, json.loads((RUN / "LOCK.json").read_bytes())["sha256"])
    verify_hashes(BASE / "generation", json.loads((BASE / "generation/LOCK.json").read_bytes()))
    verify_hashes(ROOT, json.loads((BASE / "LOCK.json").read_bytes())["sha256"])
    manifest = json.loads((RUN / "rank-manifest.json").read_bytes())
    previous = json.loads((BASE / "generation/run-manifest.json").read_bytes())["config"]
    config = dict(
        previous,
        approval_reference="user-requested-21-English-retrieval-generations-20261130",
        cost_limit="0.26",
        price_reference="https://api-docs.deepseek.com/zh-cn/quick_start/pricing/ 2026-11-30",
    )
    if (
        any(config[k] != v for k, v in manifest["generator_both_arms"].items())
        or config["max_calls"] != 21
        or not manifest["local_input_tokens_verified"]
    ):
        raise ValueError("Frozen model settings, call count or verified token counts differ")
    pairs = read_rows(RUN / "paired-rankings.jsonl")
    packets = read_rows(RUN / "en-messages.jsonl")
    counts = read_rows(RUN / "input-tokens.jsonl")
    control = read_rows(BASE / "requests/requests.jsonl")
    split = read_rows(BASE / "requests/split.jsonl")
    if (
        len(pairs) != config["max_calls"]
        or any(t.keys() != pairs.keys() for t in (packets, counts, control, split))
        or any(row["split"] != "dev" for row in split.values())
    ):
        raise ValueError("Expected exactly the locked development IDs")
    docs = {}
    for revision_key, expected_hash in manifest["corpus"].items():
        document_id, revision = revision_key.split("@")
        doc = load_canonical_document(ROOT / "data/corpus", document_id=document_id, revision=revision)
        if doc.metadata["text_hash"] != expected_hash:
            raise ValueError("Canonical document differs from frozen retrieval")
        docs[(document_id, revision)] = doc.text
    prepared = {}
    for qid, pair in pairs.items():
        baseline = control[qid]
        messages = packets[qid]["messages"]
        if (
            digest(messages) != pair["en"]["messages_sha256"]
            or baseline["question"] != pair["question"]
            or baseline["corpus_hashes"] != manifest["corpus"]
            or baseline["retrieval"] != manifest["retrieval_both_arms"]
            or json.loads(baseline["prompt_template"]) != manifest["template_both_arms"]
        ):
            raise ValueError(f"Generator input or control changed for {qid}")
        ranks = pair["en"]["top5"]
        ranked = [
            {**c, "text": docs[c["document_id"], c["revision"]][c["start_char"] : c["end_char"]]}
            for c in ranks
        ]
        if len(ranked) != 5 or pack(pair["question"], ranked) != messages:
            raise ValueError(f"Frozen passages do not reproduce the archived messages for {qid}")
        chunks = [{"text": c["text"], "score": c["score"]} for c in ranked]
        request = {
            "question_id": qid,
            "question": pair["question"],
            "messages": messages,
            "prompt": json.dumps(messages, ensure_ascii=False, separators=(",", ":")),
            "prompt_template": baseline["prompt_template"],
            "replicate_id": baseline["replicate_id"],
            "chunks": chunks,
            "retained_intervals": [{k: v for k, v in c.items() if k != "score"} for c in ranks],
            "retrieval": baseline["retrieval"],
            "corpus_hashes": baseline["corpus_hashes"],
            "context_sha256": digest(chunks),
        }
        check = {
            "request_sha256": digest(request),
            "includes_message_overhead": True,
            "tokenizer_id": config["tokenizer_id"],
            "input_tokens": counts[qid]["en"],
        }
        prepared[qid] = (request, check)
    return prepared, config


def run_manifest(inputs, config):
    files = [
        RUN / "LOCK.json",
        BASE / "generation/LOCK.json",
        ROOT / "research/SEMANTIC_RUBRIC.md",
        ROOT / "research/query-language-dev-v1/GENERATION_DESIGN.md",
        Path(__file__),
        ROOT / "backend/app/evaluation/collection.py",
        ROOT / "backend/app/evaluation/deepseek_transport.py",
    ]
    return {
        "retrieval_commit": "145292a47ba82076742583ff4a051398ac9033ad",
        "config": config,
        "modes": {"generate": "A, every frozen dev question once", "auto_retries": 0},
        "requests": {
            qid: {"request_sha256": check["request_sha256"], "input_tokens": check["input_tokens"]}
            for qid, (_, check) in inputs.items()
        },
        "sha256_lf": {
            p.relative_to(ROOT).as_posix(): sha(p.read_bytes().replace(b"\r\n", b"\n")) for p in files
        },
    }


def verify_return(row, check, config):
    if (
        row["execution_status"] != "ok"
        or row["model"] != config["requested_model"]
        or not row["usage"]
        or row["usage"]["input_tokens"] != check["input_tokens"]
        or row["usage"]["output_tokens"] > config["max_output_tokens"]
    ):
        raise RuntimeError(f"Inspect recorded {row['question_id']} attempt ({row['error_type']}), no retry")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--execute", choices=("first", "remaining"))
    args = parser.parse_args()
    inputs, config = prepare()
    manifest = run_manifest(inputs, config)
    manifest_file = OUT / "run-manifest.json"
    if args.freeze:
        OUT.mkdir(parents=True, exist_ok=True)
        write_json(manifest_file, manifest)
    if not args.execute:
        total = sum(check["input_tokens"] for _, check in inputs.values())
        print(f"Offline: {len(inputs)} packets, {total} input tokens")
        return
    if json.loads(manifest_file.read_bytes()) != manifest:
        raise ValueError("Pre-generation manifest changed")
    if (OUT / "cache-21.jsonl").exists():
        raise ValueError("Final cache exists; this batch has already run")
    if not JOURNAL.is_file() and ((OUT / "cache-01.jsonl").exists() or args.execute == "remaining"):
        raise ValueError("Cannot resume without the original journal")
    from dotenv import dotenv_values

    key = os.environ.get("DEEPSEEK_API_KEY") or dotenv_values(ROOT / ".env").get("DEEPSEEK_API_KEY")
    if not key:
        raise ValueError("DeepSeek credential missing")
    transport = DeepSeekTransport(key)
    try:
        collector = ResponseCollector(JOURNAL, config, transport)
        ids = list(inputs)
        with collector.connect() as db:
            previous = dict(db.execute("SELECT question_id, result_json FROM attempts"))
        if set(previous) - inputs.keys() or any(row is None for row in previous.values()):
            raise RuntimeError("Unexpected or unresolved journal entry")
        for qid, data in previous.items():
            verify_return(json.loads(data), inputs[qid][1], config)
        if args.execute == "remaining":
            if ids[0] not in previous or not (OUT / "cache-01.jsonl").is_file():
                raise ValueError("Verify the first response before continuing")
            if read_rows(OUT / "cache-01.jsonl") != {ids[0]: json.loads(previous[ids[0]])}:
                raise ValueError("First response differs from the journal")
        elif len(previous) > 1:
            raise ValueError("Collection has passed the first-call stage")
        selected = ids[:1] if args.execute == "first" else ids
        for qid in selected:
            request, check = inputs[qid]
            row = collector.collect(request, check)
            verify_return(row, check, config)
            print(qid, row["model"], row["usage"], row["finish_reason"], flush=True)
        snapshot = OUT / f"cache-{len(selected):02}.jsonl"
        if not snapshot.exists():
            collector.export_cache(snapshot)
    finally:
        transport.close()


if __name__ == "__main__":
    main()
