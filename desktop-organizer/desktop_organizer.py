"""MCP server for browsing and tidying one folder. Set MCP_ROOT_DIR to choose it."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("desktop-file-organizer")

# The one folder this server is allowed to touch
ROOT_DIR = Path(os.environ.get("MCP_ROOT_DIR", str(Path.home() / "Documents"))).expanduser().resolve()

# Only these are opened as text
TEXT_EXTS = {
    ".txt", ".md", ".log", ".csv", ".tsv", ".json", ".yaml", ".yml",
    ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".java",
    ".c", ".cpp", ".h", ".hpp", ".go", ".rs", ".sh", ".ps1"
}

DEFAULT_MAX_READ_CHARS = 20_000


class SafePathError(Exception):
    pass


def _safe_resolve(relative_path: str) -> Path:
    """Turn a relative path into a full one, refusing anything outside ROOT_DIR."""
    rel = (relative_path or ".").strip()

    rel = rel.replace("\\", "/").lstrip("/")

    candidate = (ROOT_DIR / rel).resolve()
    try:
        candidate.relative_to(ROOT_DIR)
    except ValueError:
        raise SafePathError(f"Path escapes root. Root={ROOT_DIR} Given={relative_path}")
    return candidate


def _is_text_file(path: Path) -> bool:
    return path.suffix.lower() in TEXT_EXTS


def _sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _file_meta(path: Path) -> dict[str, Any]:
    st = path.stat()
    return {
        "path": str(path),
        "relative_path": str(path.relative_to(ROOT_DIR)),
        "is_dir": path.is_dir(),
        "size_bytes": st.st_size,
        "modified": datetime.fromtimestamp(st.st_mtime).isoformat(),
        "created": datetime.fromtimestamp(st.st_ctime).isoformat(),
        "ext": path.suffix.lower(),
    }


def _iter_tree(base: Path, max_depth: int, max_entries: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    base_depth = len(base.parts)

    # Walked by hand so it can stop at max_entries
    stack = [base]
    while stack and len(results) < max_entries:
        current = stack.pop()
        depth = len(current.parts) - base_depth
        if depth > max_depth:
            continue

        results.append(_file_meta(current))

        if current.is_dir() and depth < max_depth:
            try:
                children = list(current.iterdir())
            except PermissionError:
                continue

            # folders first, then files
            children.sort(key=lambda p: (not p.is_dir(), p.name.lower()))
            # reversed because the stack pops from the end
            for child in reversed(children):
                if len(results) >= max_entries:
                    break
                stack.append(child)

    return results


def _read_text(path: Path, max_chars: int) -> str:
    # odd encodings shouldn't crash the server
    with path.open("r", encoding="utf-8", errors="replace") as f:
        return f.read(max_chars)


def _search_in_text(path: Path, pattern: re.Pattern, max_chars: int) -> list[tuple[int, str]]:
    """Up to 20 matches as (line number, text)."""
    matches: list[tuple[int, str]] = []
    text = _read_text(path, max_chars=max_chars)
    for i, line in enumerate(text.splitlines(), start=1):
        if pattern.search(line):
            matches.append((i, line[:500]))
            if len(matches) >= 20:
                break
    return matches


@mcp.tool()
def get_root_dir() -> dict[str, Any]:
    """Return the currently configured root directory for all file operations."""
    return {"root_dir": str(ROOT_DIR)}


@mcp.tool()
def list_dir(relative_path: str = ".", max_entries: int = 200) -> dict[str, Any]:
    """List a directory (non-recursive) under the root."""
    path = _safe_resolve(relative_path)
    if not path.exists():
        return {"error": "Not found", "relative_path": relative_path}

    if not path.is_dir():
        return {"error": "Not a directory", "relative_path": relative_path}

    items = []
    for i, p in enumerate(sorted(path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))):
        if i >= max_entries:
            break
        items.append(_file_meta(p))
    return {"relative_path": str(path.relative_to(ROOT_DIR)), "items": items, "truncated": len(items) >= max_entries}


@mcp.tool()
def tree(relative_path: str = ".", max_depth: int = 3, max_entries: int = 500) -> dict[str, Any]:
    """Return a recursive tree (metadata list) under the root."""
    base = _safe_resolve(relative_path)
    if not base.exists():
        return {"error": "Not found", "relative_path": relative_path}
    items = _iter_tree(base, max_depth=max_depth, max_entries=max_entries)
    return {
        "relative_path": str(base.relative_to(ROOT_DIR)),
        "max_depth": max_depth,
        "items": items,
        "truncated": len(items) >= max_entries,
    }


@mcp.tool()
def read_text_file(relative_path: str, max_chars: int = DEFAULT_MAX_READ_CHARS) -> dict[str, Any]:
    """Read a text file under the root (limited chars)."""
    path = _safe_resolve(relative_path)
    if not path.exists() or path.is_dir():
        return {"error": "Not a file", "relative_path": relative_path}

    if not _is_text_file(path):
        return {"error": "Not a supported text type", "relative_path": relative_path, "ext": path.suffix.lower()}

    return {"relative_path": str(path.relative_to(ROOT_DIR)), "content": _read_text(path, max_chars=max_chars)}


@mcp.tool()
def write_text_file(relative_path: str, content: str, overwrite: bool = False) -> dict[str, Any]:
    """Write a text file under the root."""
    path = _safe_resolve(relative_path)

    if path.exists() and not overwrite:
        return {"error": "File exists (set overwrite=true)", "relative_path": relative_path}

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return {"ok": True, "relative_path": str(path.relative_to(ROOT_DIR))}


@mcp.tool()
def file_metadata(relative_path: str, include_hash: bool = False) -> dict[str, Any]:
    """Get metadata for a file or folder; optionally compute sha256 for files."""
    path = _safe_resolve(relative_path)
    if not path.exists():
        return {"error": "Not found", "relative_path": relative_path}

    meta = _file_meta(path)
    if include_hash and path.is_file():
        meta["sha256"] = _sha256(path)
    return meta


@mcp.tool()
def search_files(
    query: str,
    relative_path: str = ".",
    mode: str = "name",   # "name" or "content" or "both"
    case_sensitive: bool = False,
    max_results: int = 100,
    max_file_chars: int = 200_000
) -> dict[str, Any]:
    """
    Search under a folder:
    - mode="name": filename/relative path match
    - mode="content": search within text files
    - mode="both": do both
    """
    base = _safe_resolve(relative_path)
    if not base.exists() or not base.is_dir():
        return {"error": "Not a folder", "relative_path": relative_path}

    flags = 0 if case_sensitive else re.IGNORECASE
    pattern = re.compile(re.escape(query), flags)

    results: list[dict[str, Any]] = []
    for item in base.rglob("*"):
        if len(results) >= max_results:
            break

        rel = str(item.relative_to(ROOT_DIR))
        name_hit = pattern.search(item.name) is not None or pattern.search(rel) is not None

        content_hits: list[tuple[int, str]] = []
        if item.is_file() and _is_text_file(item) and mode in ("content", "both"):
            try:
                content_hits = _search_in_text(item, pattern, max_chars=max_file_chars)
            except Exception:
                content_hits = []

        if (mode == "name" and name_hit) or (mode == "content" and content_hits) or (mode == "both" and (name_hit or content_hits)):
            r = _file_meta(item)
            if content_hits:
                r["content_matches"] = [{"line": ln, "text": txt} for ln, txt in content_hits]
            results.append(r)

    return {
        "query": query,
        "mode": mode,
        "base": str(base.relative_to(ROOT_DIR)),
        "results": results,
        "truncated": len(results) >= max_results
    }


@mcp.tool()
def move_path(
    src_relative: str,
    dst_relative: str,
    overwrite: bool = False,
    dry_run: bool = True
) -> dict[str, Any]:
    """
    Move/rename a file or folder under root.
    Defaults to dry_run=true for safety.
    """
    src = _safe_resolve(src_relative)
    dst = _safe_resolve(dst_relative)

    if ROOT_DIR in (src, dst):
        return {"error": "The root folder can't be moved or replaced", "src": src_relative, "dst": dst_relative}

    if not src.exists():
        return {"error": "Source not found", "src": src_relative, "dst": dst_relative}

    if dst.exists() and not overwrite:
        return {"error": "Destination exists (set overwrite=true)", "src": src_relative, "dst": dst_relative}

    plan = {"action": "move", "src": str(src.relative_to(ROOT_DIR)), "dst": str(dst.relative_to(ROOT_DIR)), "dry_run": dry_run}

    if dry_run:
        return {"ok": True, "plan": plan}

    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and overwrite:
        if dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()

    shutil.move(str(src), str(dst))
    return {"ok": True, "plan": plan}


@mcp.tool()
def delete_path(relative_path: str, dry_run: bool = True) -> dict[str, Any]:
    """
    Delete a file or folder under root. Defaults to dry_run=true.
    """
    path = _safe_resolve(relative_path)
    if not path.exists():
        return {"error": "Not found", "relative_path": relative_path}

    if path == ROOT_DIR:
        return {"error": "The root folder can't be deleted", "relative_path": relative_path}

    plan = {"action": "delete", "path": str(path.relative_to(ROOT_DIR)), "dry_run": dry_run}
    if dry_run:
        return {"ok": True, "plan": plan}

    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()
    return {"ok": True, "plan": plan}


@mcp.tool()
def find_duplicates(relative_path: str = ".", max_files: int = 2000) -> dict[str, Any]:
    """
    Find duplicate files by sha256, under a folder (limited to max_files).
    """
    base = _safe_resolve(relative_path)
    if not base.exists() or not base.is_dir():
        return {"error": "Not a folder", "relative_path": relative_path}

    files: list[Path] = []
    for p in base.rglob("*"):
        if p.is_file():
            files.append(p)
            if len(files) >= max_files:
                break

    # files of different sizes can't match, so only hash the ones that share a size
    by_size: dict[int, list[Path]] = {}
    for p in files:
        try:
            by_size.setdefault(p.stat().st_size, []).append(p)
        except Exception:
            continue

    dup_groups: list[dict[str, Any]] = []
    for size, candidates in by_size.items():
        if len(candidates) < 2:
            continue

        by_hash: dict[str, list[str]] = {}
        for p in candidates:
            try:
                h = _sha256(p)
                by_hash.setdefault(h, []).append(str(p.relative_to(ROOT_DIR)))
            except Exception:
                continue

        for h, rels in by_hash.items():
            if len(rels) > 1:
                dup_groups.append({"sha256": h, "size_bytes": size, "files": rels})

    return {"base": str(base.relative_to(ROOT_DIR)), "duplicate_groups": dup_groups, "scanned_files": len(files)}


@mcp.tool()
def generate_index_md(relative_path: str = ".", max_depth: int = 3, output_name: str = "INDEX.md") -> dict[str, Any]:
    """
    Generate a simple markdown index of a folder tree.
    Writes INDEX.md under the chosen folder.
    """
    base = _safe_resolve(relative_path)
    if not base.exists() or not base.is_dir():
        return {"error": "Not a folder", "relative_path": relative_path}

    items = _iter_tree(base, max_depth=max_depth, max_entries=2000)
    lines = []
    lines.append(f"# Index: {base.name}")
    lines.append("")
    lines.append(f"- Root: `{str(base.relative_to(ROOT_DIR))}`")
    lines.append(f"- Generated: {datetime.now().isoformat()}")
    lines.append("")

    base_depth = len(base.parts)
    for meta in items:
        p = Path(meta["path"])
        depth = len(p.parts) - base_depth
        indent = "  " * depth
        name = p.name + ("/" if meta["is_dir"] else "")
        lines.append(f"{indent}- `{name}`")

    out_path = (base / output_name).resolve()
    try:
        out_path.relative_to(ROOT_DIR)
    except ValueError:
        return {"error": "Output path escapes root.", "output": str(out_path)}

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"ok": True, "written": str(out_path.relative_to(ROOT_DIR)), "items_indexed": len(items)}


if __name__ == "__main__":
    mcp.run()
