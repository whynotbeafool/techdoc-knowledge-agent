"""Build three generator input windows from each frozen English development query, offline."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation.selective import validate_group_split  # noqa: E402

from scripts.check_deepseek_tokens import TOKENIZER_ID, TOKENIZER_SHA256, count_request  # noqa: E402
from scripts.compare_query_languages import (  # noqa: E402
    BASE,
    DESIGN,
    RETRIEVAL,
    make_index,
    pack,
    verify_hashes,
    write_json,
)
from scripts.prepare_selective_dev import write_jsonl  # noqa: E402
from scripts.prepare_selective_requests import (  # noqa: E402
    content_hash,
    read_rows,
    sha,
    verify_ranked_context,
)

EN = ROOT / "results/selective/query-language-dev-v1"
ARM_NAMES = ("top5", "neighbor5", "top7")
CHUNK_FIELDS = ("chunk_id", "source", "page", "start_char", "end_char", "document_id", "revision")


def successor_map(chunks):
    ordered = sorted(chunks, key=lambda c: (c.document_id, c.revision, c.start_char, c.end_char, c.chunk_id))
    return {
        a.chunk_id: b.chunk_id
        for a, b in zip(ordered, ordered[1:])
        if (a.document_id, a.revision) == (b.document_id, b.revision)
    }


def neighbor_five(ranked, successors):
    """Keep three hits, append the two leaders' successors, then backfill in BM25 order."""
    by_id = {c["chunk_id"]: c for c in ranked}
    ids = list(by_id)
    next_ids = [successors[q] for q in ids[:2] if q in successors]
    selected = list(dict.fromkeys([*ids[:3], *next_ids, *ids]))[:5]
    return [by_id[q] for q in selected]


def run(output_dir, tokenizer_path=None):
    if output_dir.exists():
        raise ValueError("Choose a new packet output directory")
    files = {
        "queries": DESIGN / "queries.en.jsonl",
        "split": BASE / "requests/split.jsonl",
        "rankings": EN / "paired-rankings.jsonl",
        "messages": EN / "en-messages.jsonl",
        "tokens": EN / "input-tokens.jsonl",
        "settings": EN / "rank-manifest.json",
    }
    # Verify only the dependencies for building inputs; no labels or review packets are loaded.
    for lock, inputs in (
        (EN / "LOCK.json", [DESIGN / "LOCK.json", files["settings"]]),
        (DESIGN / "LOCK.json", [BASE / "LOCK.json", files["queries"]]),
        (BASE / "LOCK.json", [files["split"]]),
    ):
        frozen = json.loads(lock.read_bytes())["sha256"]
        paths = [p.relative_to(ROOT).as_posix() for p in inputs]
        verify_hashes(ROOT, {p: frozen[p] for p in paths})
    settings = json.loads(files["settings"].read_bytes())
    verify_hashes(EN, settings["sha256"])
    queries, split, rankings, saved_messages, counts = (
        read_rows(files[k]) for k in ("queries", "split", "rankings", "messages", "tokens")
    )
    validate_group_split(list(split.values()), enforce_assignment=True)
    if (
        len(split) != 21
        or any(r["split"] != "dev" for r in split.values())
        or any(table.keys() != split.keys() for table in (queries, rankings, saved_messages, counts))
    ):
        raise ValueError("Expected exactly the frozen 21 development questions")
    index, corpus = make_index()
    if (
        corpus != settings["corpus"]
        or len(index.chunks) != settings["chunk_count"]
        or RETRIEVAL != settings["retrieval_both_arms"]
    ):
        raise ValueError("Frozen corpus, chunking or BM25 configuration changed")
    generator = settings["generator_both_arms"]
    tokenizer = None
    if tokenizer_path is not None:
        from tokenizers import Tokenizer

        if sha(tokenizer_path.read_bytes()) != TOKENIZER_SHA256 or generator["tokenizer_id"] != TOKENIZER_ID:
            raise ValueError("Unexpected tokenizer")
        tokenizer = Tokenizer.from_file(str(tokenizer_path))
    successors = successor_map(index.chunks)
    rows = []
    for qid, frozen in rankings.items():
        question = frozen["question"]
        query = queries[qid]["query_en"]
        if query != frozen["en"]["retrieval_query"]:
            raise ValueError(f"English query changed: {qid}")
        ranked = index.query_chunks(query, top_k=len(index.chunks))
        positions = {c["chunk_id"]: rank for rank, c in enumerate(ranked, 1)}
        if len(positions) != len(index.chunks):
            raise ValueError("Expected a distinct full-corpus ranking")
        verify_ranked_context(
            [{k: v for k, v in c.items() if k != "text"} for c in ranked[:5]], frozen["en"]["top5"]
        )
        windows = {"top5": ranked[:5], "neighbor5": neighbor_five(ranked, successors), "top7": ranked[:7]}
        arms = {}
        for arm, chunks in windows.items():
            messages = pack(question, chunks)
            packet_hash = content_hash(messages)
            count = None
            if tokenizer is not None:
                request = {"question_id": qid, "messages": messages, "prompt": json.dumps(messages)}
                count = count_request(request, tokenizer)["input_tokens"]
                if count > generator["max_input_tokens"]:
                    raise ValueError(f"Context exceeds input budget: {arm}/{qid}")
            if arm == "top5" and (
                messages != saved_messages[qid]["messages"]
                or packet_hash != frozen["en"]["messages_sha256"]
                or (count is not None and count != counts[qid]["en"])
            ):
                raise ValueError(f"Top-5 differs from frozen input: {qid}")
            arms[arm] = {
                "chunks": [
                    {**{k: c[k] for k in CHUNK_FIELDS}, "bm25_rank": positions[c["chunk_id"]]} for c in chunks
                ],
                "messages": messages,
                "messages_sha256": packet_hash,
                "input_tokens": count,
            }
        rows.append({"question_id": qid, "question": question, "query_en": query, "arms": arms})
    token_stats = {}
    if tokenizer is not None:
        for arm in ARM_NAMES:
            measured = [r["arms"][arm]["input_tokens"] for r in rows]
            token_stats[arm] = {"sum": sum(measured), "min": min(measured), "max": max(measured)}
    output_dir.mkdir(parents=True)
    target = output_dir / "packets.jsonl"
    write_jsonl(target, rows)
    manifest = {
        "scope": "frozen English BM25 development queries; generator input only",
        "development_questions": len(rows),
        "generation_calls": 0,
        "formal_test_questions_evaluated": 0,
        "corpus": corpus,
        "retrieval_baseline": RETRIEVAL,
        "generator_settings": generator,
        "token_counts_verified": tokenizer is not None,
        "input_tokens": token_stats,
        "inputs_sha256": {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in files.values()},
        "sha256": {target.name: sha(target.read_bytes())},
    }
    write_json(output_dir / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--tokenizer", type=Path, help="Local pinned tokenizer.json for exact input counts")
    args = parser.parse_args()
    run(args.output_dir, args.tokenizer)
