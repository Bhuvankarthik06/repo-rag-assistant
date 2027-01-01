"""Rank Python chunks by keyword relevance."""

import argparse
import json
from pathlib import Path
import re

from rank_bm25 import BM25Plus

from semantic import semantic_ranking


def tokenize(text: str) -> list[str]:
    """Keep each identifier and add its individual words."""
    tokens = []
    for name in re.findall(r"\w+", text):
        tokens.append(name.casefold())
        # Split HTTPServer before Server, then split loginUser before User.
        spaced = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", name)
        spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", spaced)
        for part in spaced.replace("_", " ").split():
            if part != name:
                tokens.append(part.casefold())
    return tokens


def keyword_ranking(chunks, terms, limit):
    documents = []
    for chunk in chunks:
        fields = [chunk["name"], chunk.get("parent_name") or "",
                  chunk["file_path"], chunk["source"]]
        documents.append(tokenize(" ".join(fields)))

    # BM25Plus keeps common words searchable even in a single-chunk file.
    # A zero delta gives nonmatching documents a score of zero.
    index = BM25Plus(documents, delta=0)
    scores = index.get_scores(terms)
    ranked = sorted(range(len(chunks)), key=scores.__getitem__, reverse=True)
    return [i for i in ranked[:limit] if scores[i] > 0]


def reciprocal_rank_fusion(*rankings):
    """Reward high ranks and agreement without comparing raw scores."""
    scores = {}
    for ranking in rankings:
        for rank, index in enumerate(ranking, 1):
            scores[index] = scores.get(index, 0) + 1 / (60 + rank)
    return sorted(scores, key=scores.get, reverse=True)


def search(chunks: list[dict], query: str, top: int = 5, mode="hybrid") -> list[dict]:
    terms = tokenize(query)
    if not terms:
        raise ValueError("Enter at least one search word.")
    if top < 1:
        raise ValueError("--top must be positive.")
    if not chunks:
        return []

    limit = min(len(chunks), max(50, top))
    if mode == "keyword":
        ranked = keyword_ranking(chunks, terms, top)
    elif mode == "semantic":
        ranked = semantic_ranking(chunks, query, min(top, len(chunks)))
    elif mode == "hybrid":
        keywords = keyword_ranking(chunks, terms, limit)
        semantic = semantic_ranking(chunks, query, limit)
        ranked = reciprocal_rank_fusion(keywords, semantic)
    else:
        raise ValueError("Unknown search mode.")
    return [chunks[i] for i in ranked[:top]]


def load_chunks(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    chunks = json.loads(text) if text.strip() else []
    if not isinstance(chunks, list):
        raise ValueError("Expected a JSON array of chunks.")
    if not chunks:
        raise ValueError(f"{path} is empty. Run scan_repo.py first.")
    return chunks


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--chunks", type=Path, default=Path("chunks.json"))
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--mode", choices=["keyword", "semantic", "hybrid"], default="hybrid")
    args = parser.parse_args(argv)
    try:
        results = search(load_chunks(args.chunks), args.query, args.top, args.mode)
        if not results:
            print("No matches found.")
        for rank, chunk in enumerate(results, 1):
            print(f"{rank}. {chunk['name']}  {chunk['file_path']}:"
                  f"{chunk['start_line']}-{chunk['end_line']}  {chunk['commit_hash']}")
    except FileNotFoundError:
        parser.error(f"Chunk file not found: {args.chunks}. Run scan_repo.py first.")
    except (KeyError, TypeError):
        parser.error("Invalid chunk fields. Regenerate the file with scan_repo.py.")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
