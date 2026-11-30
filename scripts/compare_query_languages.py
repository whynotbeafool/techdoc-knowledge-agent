"""Reproduce the Chinese BM25 control and rank once with each fixed English translation."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.corpus import load_active_revision_records, load_canonical_document  # noqa: E402
from app.evaluation.retrieval import TOKEN_PATTERN, BM25Retriever  # noqa: E402
from app.evaluation.selective import validate_group_split  # noqa: E402
from app.rag.chunker import chunk_canonical_document  # noqa: E402
from app.rag.generator import SYSTEM_PROMPT, build_context  # noqa: E402

from scripts.check_deepseek_tokens import TOKENIZER_ID, TOKENIZER_SHA256, count_request  # noqa: E402
from scripts.prepare_selective_dev import write_jsonl  # noqa: E402
from scripts.prepare_selective_requests import (  # noqa: E402
    USER_TEMPLATE,
    content_hash,
    read_rows,
    sha,
    verify_ranked_context,
)

BASE = ROOT / "results/selective/reviewed-dev-v1"
DESIGN = ROOT / "research/query-language-dev-v1"
DATASET = ROOT / "research/reviewed-24-v1"
RETRIEVAL = {"method": "bm25", "top_k": 5, "chunk_size": 800, "k1": 1.5, "b": 0.75}


def verify_hashes(directory, hashes):
    for name, expected in hashes.items():
        if sha((directory / name).read_bytes()) != expected:
            raise ValueError(f"File differs from lock: {name}")


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def pack(question, ranked):
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_TEMPLATE.format(context=build_context(ranked), question=question)},
    ]


def make_index():
    chunks = []
    corpus = ROOT / "data/corpus"
    active = load_active_revision_records(corpus)
    for record in active:
        doc = load_canonical_document(corpus, document_id=record["document_id"], revision=record["revision"])
        chunks.extend(chunk_canonical_document(doc, max_chars=RETRIEVAL["chunk_size"]))
    corpus_hashes = {r["document_id"] + "@" + r["revision"]: r["text_hash"] for r in active}
    return BM25Retriever(chunks, k1=RETRIEVAL["k1"], b=RETRIEVAL["b"]), corpus_hashes


def run(output_dir, tokenizer_path=None):
    if output_dir.exists():
        raise ValueError("Choose a new result directory")
    design_lock = json.loads((DESIGN / "LOCK.json").read_bytes())
    verify_hashes(ROOT, design_lock["sha256"])
    verify_hashes(ROOT, json.loads((BASE / "LOCK.json").read_bytes())["sha256"])
    public = read_rows(BASE / "features/public-questions.jsonl")
    split = read_rows(BASE / "features/split.jsonl")
    translations = read_rows(DESIGN / "queries.en.jsonl")
    control = read_rows(BASE / "features/runtime-features.jsonl")
    requests = read_rows(BASE / "requests/requests.jsonl")
    validate_group_split(list(split.values()), enforce_assignment=True)
    if (
        len(public) != design_lock["query_count"]
        or any(table.keys() != public.keys() for table in (split, translations, control, requests))
        or any(row["split"] != "dev" for row in split.values())
    ):
        raise ValueError("The paired query sets must match the locked dev IDs")
    config = json.loads((BASE / "generation/run-manifest.json").read_bytes())["config"]
    generator = {
        k: config[k]
        for k in (
            "provider",
            "endpoint",
            "requested_model",
            "thinking",
            "temperature",
            "max_input_tokens",
            "max_output_tokens",
            "tokenizer_id",
        )
    }
    index, corpus_hashes = make_index()
    if len(index.chunks) != json.loads((BASE / "features/manifest.json").read_bytes())["chunk_n"]:
        raise ValueError("Chunk count differs from control")
    tokenizer = None
    if tokenizer_path:
        from tokenizers import Tokenizer

        if sha(tokenizer_path.read_bytes()) != TOKENIZER_SHA256 or generator["tokenizer_id"] != TOKENIZER_ID:
            raise ValueError("Tokenizer differs from the baseline configuration")
        tokenizer = Tokenizer.from_file(str(tokenizer_path))
    baseline_counts = read_rows(BASE / "tokens.jsonl")
    pairs, english_messages, counts = [], [], []
    template = {"system": SYSTEM_PROMPT, "user": USER_TEMPLATE}
    for qid, item in public.items():
        translation = translations[qid]
        if set(item) != {"question_id", "question"} or set(translation) != {"question_id", "query_en"}:
            raise ValueError("Unexpected input to query translation comparison")
        question = item["question"]
        saved = requests[qid]
        if (
            saved["question"] != question
            or saved["retrieval"] != RETRIEVAL
            or saved["corpus_hashes"] != corpus_hashes
            or json.loads(saved["prompt_template"]) != template
        ):
            raise ValueError(f"Changed baseline question, retrieval, corpus or template: {qid}")
        pair = {"question_id": qid, "question": question}
        count_row = {"question_id": qid}
        for arm, query in (("zh", question), ("en", translation["query_en"])):
            ranked = index.query_chunks(query, top_k=RETRIEVAL["top_k"])
            messages = pack(question, ranked)
            if arm == "zh":
                verify_ranked_context(ranked, control[qid]["retrieved"])
                if messages != saved["messages"] or content_hash(messages) != saved["messages_sha256"]:
                    raise ValueError(f"Reconstructed generator input differs: {qid}")
            else:
                english_messages.append({"question_id": qid, "messages": messages})
            pair[arm] = {
                "retrieval_query": query,
                "query_terms": TOKEN_PATTERN.findall(query.lower()),
                "messages_sha256": content_hash(messages),
                "top5": [{k: v for k, v in c.items() if k != "text"} for c in ranked],
            }
            if tokenizer:
                request = {"question_id": qid, "messages": messages, "prompt": json.dumps(messages)}
                count = count_request(request, tokenizer)["input_tokens"]
                if count > generator["max_input_tokens"] or (
                    arm == "zh" and count != baseline_counts[qid]["input_tokens"]
                ):
                    raise ValueError(f"Input count outside frozen controls: {qid}")
                count_row[arm] = count
        pairs.append(pair)
        if tokenizer:
            counts.append(count_row)

    output_dir.mkdir(parents=True)
    write_jsonl(output_dir / "paired-rankings.jsonl", pairs)
    write_jsonl(output_dir / "en-messages.jsonl", english_messages)
    if tokenizer:
        write_jsonl(output_dir / "input-tokens.jsonl", counts)
    write_json(
        output_dir / "rank-manifest.json",
        {
            "design_lock_sha256": sha((DESIGN / "LOCK.json").read_bytes()),
            "baseline_commit": design_lock["baseline_commit"],
            "question_count": len(pairs),
            "chunk_count": len(index.chunks),
            "corpus": corpus_hashes,
            "retrieval_both_arms": RETRIEVAL,
            "generator_both_arms": generator,
            "template_both_arms": template,
            "baseline_rankings_and_messages_verified": len(pairs),
            "generation_calls": 0,
            "local_input_tokens_verified": bool(tokenizer),
            "ranking_source_sha256_lf": sha(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
            "sha256": {p.name: sha(p.read_bytes()) for p in sorted(output_dir.glob("*.jsonl"))},
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, help="Optional pinned V4.1 tokenizer.json for input counts")
    args = parser.parse_args()
    run(args.output_dir, args.tokenizer)
