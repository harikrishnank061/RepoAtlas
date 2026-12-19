"""Bounded, non-executing ingestion. Archives are read in memory, never extracted."""

import ast
import io
import posixpath
import re
import stat
import zipfile
import zlib
from pathlib import PurePosixPath

MAX_ARCHIVE = 20 * 1024 * 1024
MAX_EXPANDED = 40 * 1024 * 1024
MAX_FILE = 200 * 1024
MAX_FILES = 1500
MAX_CHUNKS = 3000
EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".java",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".cs",
    ".cpp",
    ".c",
    ".h",
    ".sql",
    ".md",
    ".txt",
    ".toml",
    ".yaml",
    ".yml",
    ".json",
    ".html",
    ".css",
    ".sh",
    ".dockerfile",
}
EXCLUDED = {
    "node_modules",
    "vendor",
    ".git",
    ".venv",
    "venv",
    "dist",
    "build",
    "coverage",
    "__pycache__",
    ".next",
    "data",
    ".idea",
    ".vscode",
}
SECRET_NAMES = {
    "credentials.json",
    "service-account.json",
    "package-lock.json",
    "yarn.lock",
    "poetry.lock",
    "pnpm-lock.yaml",
}


def redact(text):
    text = re.sub(
        r"-----BEGIN [^-]*PRIVATE KEY-----[\s\S]*?-----END [^-]*PRIVATE KEY-----",
        lambda m: "[REDACTED PRIVATE KEY]" + "\n" * m.group(0).count("\n"),
        text,
    )
    text = re.sub(
        r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16})\b", "[REDACTED TOKEN]", text
    )
    return re.sub(
        r"""(?im)((?:api[_-]?key|secret|password|access[_-]?token)\s*[:=]\s*)["'][^"'\n]{8,}["']""",
        r'\1"[REDACTED]"',
        text,
    )


def read_archive(data, strip_root=False):
    if len(data) > MAX_ARCHIVE:
        raise ValueError("Archive exceeds the 20 MB upload limit.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("Upload a valid ZIP archive.") from exc
    files, skipped, expanded = [], 0, 0
    with archive:
        entries = archive.infolist()
        if len(entries) > 12000:
            raise ValueError("Archive has too many entries.")
        for item in entries:
            expanded += item.file_size
            if expanded > MAX_EXPANDED:
                raise ValueError("Archive expands beyond the 40 MB limit.")
            name = item.filename.replace("\\", "/")
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or ":" in name or any(ord(c) < 32 for c in name):
                raise ValueError("Archive contains an unsafe path.")
            if stat.S_ISLNK(item.external_attr >> 16):
                skipped += 1
                continue
            if item.is_dir():
                continue
            if (
                any(p.lower() in EXCLUDED or p.startswith(".") for p in path.parts)
                or path.name.lower() in SECRET_NAMES
                or (path.suffix.lower() not in EXTENSIONS and path.name.lower() != "dockerfile")
                or item.file_size > MAX_FILE
            ):
                skipped += 1
                continue
            try:
                text = archive.read(item).decode("utf-8")
            except (UnicodeDecodeError, RuntimeError):
                skipped += 1
                continue
            except (zipfile.BadZipFile, NotImplementedError, zlib.error, EOFError) as exc:
                raise ValueError("Archive contains damaged or unsupported compressed data.") from exc
            if "\x00" in text or not text.strip():
                skipped += 1
                continue
            files.append({"path": str(path), "content": redact(text)})
            if len(files) > MAX_FILES:
                raise ValueError("Too many supported files; use a smaller repository (maximum 1,500 files).")
    if not files:
        raise ValueError("No supported UTF-8 source files found in this archive.")
    # Strip only a shared enclosing directory, preserving actual project paths.
    heads = {f["path"].split("/")[0] for f in files}
    if strip_root and len(heads) == 1 and all("/" in f["path"] for f in files):
        for f in files:
            f["path"] = f["path"].split("/", 1)[1]
    if len({f["path"] for f in files}) != len(files):
        raise ValueError("Archive contains duplicate source paths.")
    return sorted(files, key=lambda f: f["path"]), skipped


def chunk_file(file):
    lines = file["content"].splitlines()
    boundaries = {0, len(lines)}
    symbols = {}
    if file["path"].endswith(".py"):
        try:
            for node in ast.parse(file["content"]).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
                    boundaries.update((start, node.end_lineno))
                    symbols[start] = node.name
        except SyntaxError:
            pass
    else:
        for i, line in enumerate(lines):
            match = re.match(
                r"(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function|class|interface|def|func|fn)\s+(\w+)",
                line,
            )
            if match:
                boundaries.add(i)
                symbols[i] = match[1]
    bounds = sorted(boundaries)
    chunks = []
    for a, b in zip(bounds, bounds[1:]):
        start = a
        while start < b:
            end = min(start + 65, b)
            while end > start + 1 and len("\n".join(lines[start:end])) > 6000:
                end -= 1
            content = "\n".join(lines[start:end])
            # Avoid sending giant minified lines to embedding services.
            if content.strip() and len(content) <= 10000:
                chunks.append(
                    {
                        "path": file["path"],
                        "start_line": start + 1,
                        "end_line": end,
                        "symbol": symbols.get(a, ""),
                        "content": content,
                    }
                )
            start = end if end == b else max(start + 1, end - 8)
    return chunks


def dependency_edges(files):
    paths = {f["path"] for f in files}
    edges = set()
    for f in files:
        source, content = f["path"], f["content"]
        imports = []
        if source.endswith(".py"):
            try:
                for node in ast.walk(ast.parse(content)):
                    if isinstance(node, ast.Import):
                        imports.extend((n.name.replace(".", "/"), False) for n in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        base = (node.module or "").replace(".", "/")
                        if node.level:
                            base = "../" * (node.level - 1) + base
                        imports.append((base, bool(node.level)))
                        imports.extend((posixpath.join(base, n.name), bool(node.level)) for n in node.names)
            except SyntaxError:
                continue
        else:
            imports = [
                (m, True)
                for m in re.findall(r"""(?:from\s*|require\s*\(\s*|import\s*)["'](\.[^"']+)["']""", content)
            ]
        for module, relative in imports:
            base = posixpath.normpath(
                posixpath.join(posixpath.dirname(source), module) if relative else module
            )
            for candidate in [base] + [
                base + ext
                for ext in (".py", ".ts", ".tsx", ".js", ".jsx", "/__init__.py", "/index.ts", "/index.js")
            ]:
                if candidate in paths and candidate != source:
                    edges.add((source, candidate))
                    break
    return [{"source": a, "target": b} for a, b in sorted(edges)]
