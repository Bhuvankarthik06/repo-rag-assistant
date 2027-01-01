"""Streamlit chat for one public GitHub repository per browser session."""

from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import quote

import streamlit as st

from ask import INSUFFICIENT, ask
from scan_repo import scan_repo
from search import load_chunks


def repository_url(value):
    match = re.fullmatch(
        r"https://github[.]com/([a-zA-Z0-9-]+)/([a-zA-Z0-9_.-]+)/?", value.strip()
    )
    if not match or match[2].removesuffix(".git") in ("", ".", ".."):
        raise ValueError("Enter a public repository URL like https://github.com/pallets/flask")
    return f"https://github.com/{match[1]}/{match[2].removesuffix('.git')}"


def source_url(repo, chunk):
    path = quote(chunk["file_path"], safe="/")
    return (f"{repo}/blob/{chunk['commit_hash']}/{path}"
            f"#L{chunk['start_line']}-L{chunk['end_line']}")


def load_repository(repo):
    with tempfile.TemporaryDirectory() as temp:
        output = Path(temp) / "chunks.json"
        scan_repo(repo + ".git", output, public_only=True)
        try:
            return load_chunks(output)
        except ValueError as error:
            raise ValueError("No usable Python functions or classes found.") from error


def show_answer(repo, response):
    claims, hits, included = response
    sources = {f"C{i}": hit for i, hit in enumerate(hits, 1)}
    with st.chat_message("assistant"):
        if not claims:
            st.text(INSUFFICIENT)
        for text, key in claims:
            st.text(text)
            chunk = sources[key]
            label = f"{key} · {chunk['file_path']}:{chunk['start_line']}-{chunk['end_line']}"
            st.text(label)
            st.link_button(f"View {key} on GitHub", source_url(repo, chunk), icon=":material/open_in_new:")
        if len(included) < len(hits):
            st.warning("Some results exceeded the context limit. See retrieved code below.")
        with st.expander(f"Retrieved code ({len(hits)})"):
            for key, chunk in sources.items():
                status = "" if key in included else " · omitted from prompt"
                st.text(f"{key} · {chunk['file_path']}:{chunk['start_line']}-{chunk['end_line']}{status}")
                st.code(chunk["source"], language="python")


def main():
    st.set_page_config(page_title="Repository chat", page_icon=":material/code:")
    state = st.session_state
    st.title("Repository chat")
    with st.form("repository"):
        field, action = st.columns([5, 1], vertical_alignment="bottom")
        url = field.text_input("Public GitHub repository", placeholder="https://github.com/pallets/flask")
        with action:
            load = st.form_submit_button("Load", type="primary", width="stretch")
    if load:
        try:
            repo = repository_url(url)
            with st.spinner("Cloning the repository and extracting Python definitions…"):
                chunks = load_repository(repo)
            if repo != state.get("repo") or chunks != state.get("chunks"):
                state.history = []
            state.repo, state.chunks = repo, chunks
        except subprocess.TimeoutExpired:
            st.error("Clone timed out after 120 seconds. Try a smaller repository.")
        except subprocess.CalledProcessError:
            st.error("Clone failed. Check the URL, public access and network connection.")
        except OSError:
            st.error("Could not scan the repository. Check Git installation and disk access.")
        except ValueError as error:
            st.error(str(error))

    if "repo" not in state:
        st.info("Load a public Python repository to start asking questions.")
        return

    repo = state.repo
    st.text(f"{repo.removeprefix('https://github.com/')}  ·  {state.chunks[0]['commit_hash'][:10]}  ·  {len(state.chunks)} definitions")
    st.caption("Each question is answered independently. Earlier messages are for reference only.")
    for question, response in state.history:
        st.chat_message("user").text(question)
        show_answer(repo, response)

    question = st.chat_input("Ask about this repository")
    if question:
        st.chat_message("user").text(question)
        try:
            with st.spinner("Searching the code and asking local Ollama…"):
                response = ask(question, state.chunks, "qwen2.5:3b", details=True)
        except ValueError as error:
            st.error(str(error))
            return
        except Exception:
            st.error("Search failed. Check the MiniLM download, Chroma storage and server logs.")
            return
        state.history.append((question, response))
        show_answer(repo, response)


if __name__ == "__main__":
    main()
