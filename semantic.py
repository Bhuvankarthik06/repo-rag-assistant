"""Local MiniLM embeddings and a persistent Chroma index."""

from functools import cache
import hashlib
import json

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
OVERLAP = 32


@cache
def load_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL, revision=REVISION).eval()


def windows(model, text):
    """Keep the tokenizer's overflow windows, including the final partial one."""
    features = model.tokenizer(
        text, max_length=model.max_seq_length, truncation=True,
        stride=OVERLAP, return_overflowing_tokens=True,
    )
    features.pop("overflow_to_sample_mapping")
    for i in range(len(features["input_ids"])):
        yield {key: values[i] for key, values in features.items()}


def embed(model, batch):
    import torch

    # Pass token IDs directly so no second tokenization can truncate a window.
    inputs = model.tokenizer.pad(batch, return_tensors="pt").to(model.device)
    with torch.inference_mode():
        vectors = model(dict(inputs))["sentence_embedding"]
        return torch.nn.functional.normalize(vectors).cpu().numpy()


def index_chunks(client, chunks, model):
    # A different snapshot or embedding configuration gets a separate collection.
    snapshot = [MODEL, REVISION, model.max_seq_length, OVERLAP, chunks]
    data = json.dumps(snapshot, sort_keys=True).encode()
    name = "chunks-" + hashlib.sha256(data).hexdigest()
    collection = client.get_or_create_collection(
        name, embedding_function=None, metadata={"complete": False},
        configuration={"hnsw": {"space": "cosine"}},
    )
    if collection.metadata.get("complete"):
        return collection

    ids, batch = [], []
    for i, chunk in enumerate(chunks):
        text = "\n".join([chunk["file_path"], chunk.get("parent_name") or "",
                          chunk["name"], chunk["source"]])
        for j, window in enumerate(windows(model, text)):
            ids.append(f"{i}:{j}")
            batch.append(window)
            if len(batch) == 32:
                collection.upsert(ids=ids, embeddings=embed(model, batch))
                ids, batch = [], []
    if batch:
        collection.upsert(ids=ids, embeddings=embed(model, batch))
    collection.modify(metadata={"complete": True})
    return collection


def semantic_ranking(chunks, query, limit, directory=".chroma"):
    import chromadb
    from chromadb.config import Settings

    model = load_model()
    client = chromadb.PersistentClient(
        path=str(directory), settings=Settings(anonymized_telemetry=False)
    )
    collection = index_chunks(client, chunks, model)
    vector = model.encode([query], normalize_embeddings=True)
    total = collection.count()
    count = min(limit, total)
    while True:
        hits = collection.query(query_embeddings=vector, n_results=count, include=[])
        # Nearest windows come first. Keep only the best hit per chunk.
        ranked = list(dict.fromkeys(int(key.split(":")[0]) for key in hits["ids"][0]))
        if len(ranked) >= limit or count == total:
            return ranked[:limit]
        count = min(count * 2, total)
