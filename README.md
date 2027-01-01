# GitHub Repository RAG Assistant

Scan a public repository and search Python definitions with file and line references.
Results are ranked code references. No LLM or UI is involved.

## Run

Install Python 3.10+ and Git. From the project folder on macOS or Linux, run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scan_repo.py https://github.com/pallets/flask.git --timeout 120 --output chunks.json
```

On Windows, open PowerShell in the project folder and run

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scan_repo.py https://github.com/pallets/flask.git --timeout 120 --output chunks.json
```

Both flags are optional. The defaults shown above limit cloning to 120 seconds
and overwrite chunks.json in the current directory. A timeout stops the scan
with an error. The scanner prints sorted Python paths and keeps the temporary
shallow clone until it finishes extracting and saving the chunks.
It never imports the downloaded code.

For a two-line function in app.py, the JSON array could look like this.

```json
[
  {
    "kind": "function",
    "name": "hello",
    "parent_name": null,
    "commit_hash": "0123456789abcdef0123456789abcdef01234567",
    "file_path": "app.py",
    "start_line": 1,
    "end_line": 2,
    "source": "def hello():\n    return 'hi'"
  }
]
```

`commit_hash` identifies the exact revision scanned, using `git rev-parse HEAD`
in the temporary clone. `parent_name` is the closest enclosing class or function
(including a method), or `null` for a top-level definition.

Paths are relative to the repository. Lines start at 1 and include both ends.
Decorators count as part of the definition. Class chunks include their methods,
which also get separate chunks. Functions inside methods are functions.
Files without definitions contribute no chunks.

Tree-sitter warns about syntax errors and keeps definitions it can parse
without errors. Recovery is best effort. Unreadable files produce warnings
and the scan continues. Only regular .py files are read. The scanner skips
links, Git metadata, caches, .tox, .nox, env, .env, venv, .venv and folders
containing pyvenv.cfg. The binary check rejects null characters and decoding
errors, though some binary files may look like text.

## Search the saved chunks

After scanning, run this command in the folder containing chunks.json.
If you already installed an earlier milestone, rerun the dependency installation above.

```sh
python search.py "where is login handled" --chunks chunks.json --top 5
```

On Windows PowerShell, replace `python` with `.\.venv\Scripts\python.exe`.
The default is hybrid search over chunks.json with up to five results.
Choose a mode with `--mode`.

```sh
python search.py "handle_login" --mode keyword
python search.py "how do users sign in" --mode semantic
python search.py "where is login handled" --mode hybrid
```

- **Keyword** uses BM25Plus and requires a matching word. It works without downloading model weights.
- **Semantic** finds nearby code by meaning using cosine similarity in Chroma.
- **Hybrid** combines both lists with Reciprocal Rank Fusion. Each list contributes
  `1 / (60 + rank)` per result, starting at rank 1. We add these scores and
  sort from highest to lowest, considering up to 50 hits per list or more if
  you request more than 50. A chunk found in both lists earns both contributions.

Semantic and hybrid searches return nearest neighbors even for weak matches.
Check the cited code to confirm relevance.

### Local model and storage

The first semantic or hybrid run downloads a pinned revision of
`sentence-transformers/all-MiniLM-L6-v2` from Hugging Face and indexes
the chunks. Allow time for both steps. Embeddings are computed locally.
After the download, set `HF_HUB_OFFLINE=1` to use only cached model files.

The model accepts 256 tokens including special tokens. Longer chunks are
split into windows that overlap by 32 tokens. The best matching window
determines the chunk's semantic rank. Each chunk appears once, with its
original full line range.

Chroma stores vectors in `.chroma/` under the current directory. Each collection
is keyed by the full chunk data and model settings. Editing, removing or
reordering chunks selects a separate index automatically. Older collections
remain on disk. To reclaim space, close the program and remove the project's
`.chroma/` directory. The next semantic or hybrid run rebuilds it.

Keyword search uses BM25Plus from rank-bm25 to rank keyword matches in the name,
parent name, file path and source. Matching ignores case. For example,
`handle_login` and `handleLogin` both match `login` and retain their full
identifiers. Each result shows rank, name, file path, inclusive line range
and the scanned commit. Example output looks like this.

```text
1. handle_login  src/auth.py:4-9  0123456789abcdef0123456789abcdef01234567
```

A keyword search with no hits prints `No matches found.` Use at least one
search word and a positive result limit. If the file is missing or empty,
rerun the scanner on a repository containing Python definitions.

## Run tests

The integration test uses real MiniLM weights and a temporary Chroma database.
The first run needs internet access unless the pinned model is cached.

```sh
python -m unittest discover -s tests -v
```

In Windows PowerShell, use `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.

## Files

- scan_repo.py clones, filters, lists paths and writes JSON.
- chunker.py uses Tree-sitter to locate and copy definitions.
- search.py selects the mode, combines rankings and prints locations.
- semantic.py embeds token windows and searches Chroma.
- tests/test_retrieval.py checks fusion, long chunks and index updates.
- tests/test_search.py checks tokenization, ranking, output and input errors.
- requirements.txt pins Tree-sitter, its Python grammar and the search dependencies.
- .gitignore excludes caches, environments and the default JSON output.
- tests/test_scan_repo.py checks local cloning, filtering, warnings, timeout and JSON.
- tests/test_chunker.py checks source text, line numbers, scopes and syntax recovery.
- README.md explains setup and usage.
