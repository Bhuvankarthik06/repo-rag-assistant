"""Extract named Python definitions without importing repository code."""

import logging

from tree_sitter import Language, Parser
import tree_sitter_python

PYTHON = Language(tree_sitter_python.language())


def chunk_python(path: str, source: str, commit_hash: str) -> list[dict]:
    data = source.encode("utf-8")
    root = Parser(PYTHON).parse(data).root_node
    if root.has_error:
        logging.warning("Syntax errors in %s, keeping intact definitions", path)

    chunks = []
    # Track the closest enclosing definition even through if/try blocks.
    stack = [(root, None, None)]
    while stack:
        node, scope, parent_name = stack.pop()
        if node.type in ("class_definition", "function_definition"):
            kind = "class" if node.type == "class_definition" else (
                "method" if scope == "class" else "function"
            )
            scope = kind
            name = node.child_by_field_name("name")
            span = node.parent if node.parent.type == "decorated_definition" else node
            if name and not span.has_error:
                # Keep the original indentation on the first line too.
                start = span.start_byte - span.start_point.column
                chunks.append({
                    "kind": kind,
                    "name": name.text.decode(),
                    "parent_name": parent_name,
                    "commit_hash": commit_hash,
                    "file_path": path,
                    "start_line": span.start_point.row + 1,
                    "end_line": span.end_point.row + 1,
                    "source": data[start:span.end_byte].decode(),
                })
            if name and not name.is_missing:
                parent_name = name.text.decode()
        stack.extend((child, scope, parent_name) for child in reversed(node.named_children))
    return chunks
