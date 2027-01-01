"""List and chunk Python source in a public Git repository."""

import argparse
import json
import logging
import os
import stat
from pathlib import Path
import subprocess
import tempfile
import tokenize

from chunker import chunk_python

SKIP = {".git", "__pycache__", ".venv", "venv", ".env", "env", ".tox", ".nox"}


def read_source(path: Path) -> str | None:
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            return None
        with tokenize.open(path) as source:
            text = source.read()
            return None if "\x00" in text else text
    except (OSError, SyntaxError, UnicodeError, LookupError, ValueError) as error:
        logging.warning("Skipping %s: %s", path, error)
        return None


def sources(root: Path):
    paths = []
    for directory, folders, files in os.walk(root, onerror=logging.warning):
        base = Path(directory)
        if "pyvenv.cfg" in files:
            folders.clear()
            continue
        folders[:] = [name for name in folders if name.lower() not in SKIP]
        for name in files:
            if name.endswith(".py"):
                paths.append((base / name).relative_to(root).as_posix())
    for path in sorted(paths):
        source = read_source(root / path)
        if source is not None:
            yield path, source


def python_files(root: Path) -> list[str]:
    return [path for path, _ in sources(root)]


def scan_repo(url: str, output: Path | None = None, timeout: int = 120, *, public_only=False) -> list[str]:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "repo"
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        if public_only:
            # A browser session must not borrow the host's Git credentials.
            for key in list(env):
                if key.startswith("GIT_") or key == "SSH_ASKPASS":
                    del env[key]
            env.update(HOME=temp, XDG_CONFIG_HOME=temp, GIT_CONFIG_NOSYSTEM="1",
                       GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
        subprocess.run(
            ["git", "clone", "--quiet", "--depth", "1", "--", url, str(root)],
            check=True, timeout=timeout,
            env=env,
        )
        commit_hash = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip()
        paths = []
        chunks = []
        for path, source in sources(root):
            paths.append(path)
            if output is not None:
                chunks.extend(chunk_python(path, source, commit_hash))
        if output is not None:
            with output.open("w", encoding="utf-8") as stream:
                json.dump(chunks, stream, indent=2)
                stream.write("\n")
        return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Public HTTPS Git repository URL")
    parser.add_argument("--output", type=Path, default=Path("chunks.json"))
    parser.add_argument("--timeout", type=int, default=120, help="Clone limit in seconds")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("Timeout must be positive.")
    if not args.url.startswith("https://"):
        parser.error("Use an HTTPS repository URL.")
    try:
        for path in scan_repo(args.url, args.output, args.timeout):
            print(path)
    except subprocess.TimeoutExpired:
        parser.exit(1, f"Clone timed out after {args.timeout} seconds.\n")
    except subprocess.CalledProcessError:
        parser.exit(1, "Clone failed. Check the URL and public access.\n")
    except OSError as error:
        parser.exit(1, f"Scan failed: {error}\n")


if __name__ == "__main__":
    main()
