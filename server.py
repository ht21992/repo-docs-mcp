from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("repo-docs-mcp")

TEXT_EXTENSIONS = {
    ".py",
    ".md",
    ".txt",
    ".toml",
    ".json",
    ".yaml",
    ".yml",
    ".ini",
    ".cfg",
    ".env",
    ".gitignore",
}

IGNORE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".idea",
    ".vscode",
    "node_modules",
    "dist",
    "build",
}


PROJECT_MARKERS = {
    ".git",
    "pyproject.toml",
    "requirements.txt",
    "manage.py",
    "package.json",
    "go.mod",
    "Cargo.toml",
}


def _looks_like_project_root(path: Path) -> bool:
    return any((path / marker).exists() for marker in PROJECT_MARKERS)


def _resolve_root(project_path: str | None = None) -> Path:
    """
    Rules:
    1. If user provides a path, use it.
    2. Otherwise use only the current working directory.
    3. If cwd does not look like a real project root, fail fast.
    """
    if project_path and project_path.strip():
        path = Path(project_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Path does not exist: {path}")
        if not path.is_dir():
            raise NotADirectoryError(f"Path is not a directory: {path}")
        return path

    cwd = Path.cwd().resolve()

    if not cwd.exists():
        raise FileNotFoundError(f"Current working directory does not exist: {cwd}")
    if not cwd.is_dir():
        raise NotADirectoryError(f"Current working directory is not a directory: {cwd}")

    if not _looks_like_project_root(cwd):
        raise RuntimeError(
            "No active project directory was provided by Cline. "
            f"Current working directory is '{cwd}', which does not look like a project root. "
            "Please pass project_path explicitly."
        )

    return cwd


def _resolve_file_path(path: str) -> Path:
    raw_path = Path(path).expanduser()

    if raw_path.is_absolute():
        file_path = raw_path.resolve()
    else:
        cwd = Path.cwd().resolve()
        if not _looks_like_project_root(cwd):
            raise RuntimeError(
                "No active project directory was provided by Cline. "
                f"Current working directory is '{cwd}', which does not look like a project root. "
                "Please use an absolute file path or pass project_path explicitly."
            )
        file_path = (cwd / raw_path).resolve()

    if not file_path.exists():
        raise FileNotFoundError(f"File does not exist: {file_path}")
    if not file_path.is_file():
        raise ValueError(f"Not a file: {file_path}")

    return file_path


def _iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for filename in filenames:
            files.append(Path(dirpath) / filename)
    return files


def _read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _is_text_file(path: Path) -> bool:
    if path.suffix.lower() in TEXT_EXTENSIONS:
        return True
    return path.name in {".env", "Dockerfile", "Makefile"}


def _find_readme(root: Path) -> Path | None:
    for name in ("README.md", "readme.md", "README.txt"):
        file_path = root / name
        if file_path.exists():
            return file_path
    return None


def _detect_project_type(root: Path) -> str:
    names = {p.name for p in _iter_files(root)}

    if "package.json" in names:
        return "javascript/typescript"
    if "manage.py" in names:
        return "django"
    if "pyproject.toml" in names or "requirements.txt" in names:
        return "python"
    if "Cargo.toml" in names:
        return "rust"
    if "go.mod" in names:
        return "go"

    for path in _iter_files(root):
        if path.suffix == ".py":
            return "python"

    return "unknown"


def _detect_entry_points(root: Path) -> list[str]:
    entry_candidates = [
        "main.py",
        "app.py",
        "run.py",
        "manage.py",
        "server.py",
        "wsgi.py",
        "asgi.py",
    ]
    found: list[str] = []

    for candidate in entry_candidates:
        for path in root.rglob(candidate):
            if any(part in IGNORE_DIRS for part in path.parts):
                continue
            found.append(str(path.relative_to(root)))

    return sorted(set(found))


def _list_dependencies(root: Path) -> list[str]:
    deps: list[str] = []

    requirements = root / "requirements.txt"
    if requirements.exists():
        for line in _read_text_file(requirements).splitlines():
            clean = line.strip()
            if clean and not clean.startswith("#"):
                deps.append(clean)

    return deps[:50]


def _extract_python_symbols(path: Path) -> dict[str, Any]:
    text = _read_text_file(path)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {
            "classes": [],
            "functions": [],
            "module_docstring": None,
        }

    classes: list[str] = []
    functions: list[str] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)

    return {
        "classes": classes,
        "functions": functions,
        "module_docstring": ast.get_docstring(tree),
    }


def _top_level_tree(root: Path, max_depth: int = 2) -> str:
    lines: list[str] = [f"{root.name}/"]

    def walk(path: Path, prefix: str = "", depth: int = 0) -> None:
        if depth >= max_depth:
            return

        try:
            children = sorted(
                [p for p in path.iterdir() if p.name not in IGNORE_DIRS],
                key=lambda p: (p.is_file(), p.name.lower()),
            )
        except PermissionError:
            return

        for index, child in enumerate(children):
            connector = "└── " if index == len(children) - 1 else "├── "
            lines.append(f"{prefix}{connector}{child.name}")
            if child.is_dir():
                extension = "    " if index == len(children) - 1 else "│   "
                walk(child, prefix + extension, depth + 1)

    walk(root)
    return "\n".join(lines)


def _extract_todos_from_text(text: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    pattern = re.compile(r"\b(TODO|FIXME|NOTE|HACK)\b[:\-\s]?(.*)", re.IGNORECASE)

    for line_number, line in enumerate(text.splitlines(), start=1):
        match = pattern.search(line)
        if match:
            results.append(
                {
                    "line": line_number,
                    "tag": match.group(1).upper(),
                    "text": match.group(2).strip(),
                }
            )

    return results


@mcp.tool()
def current_project_root() -> str:
    """Return the current working directory used as the project root."""
    return str(Path.cwd().resolve())


@mcp.tool()
def project_structure(project_path: str | None = None) -> str:
    """Return a short tree view of the project structure."""
    root = _resolve_root(project_path)
    return _top_level_tree(root, max_depth=2)


@mcp.tool()
def summarize_project(project_path: str | None = None) -> dict[str, Any]:
    """Summarize the project based on files, entry points, and README."""
    root = _resolve_root(project_path)
    files = _iter_files(root)
    readme = _find_readme(root)
    project_type = _detect_project_type(root)
    entry_points = _detect_entry_points(root)
    dependencies = _list_dependencies(root)

    python_files = [f for f in files if f.suffix == ".py"]
    markdown_files = [f for f in files if f.suffix.lower() == ".md"]

    readme_preview = ""
    if readme:
        readme_preview = "\n".join(_read_text_file(readme).splitlines()[:12]).strip()

    return {
        "project_root": str(root),
        "project_name": root.name,
        "project_type": project_type,
        "total_files": len(files),
        "python_files": len(python_files),
        "markdown_files": len(markdown_files),
        "entry_points": entry_points,
        "has_readme": readme is not None,
        "dependencies_preview": dependencies[:15],
        "readme_preview": readme_preview,
    }


@mcp.tool()
def document_file(path: str) -> dict[str, Any]:
    """Describe a file, including Python classes/functions when applicable."""
    file_path = _resolve_file_path(path)
    cwd = Path.cwd().resolve()
    text = _read_text_file(file_path)

    try:
        relative_path = str(file_path.relative_to(cwd))
    except ValueError:
        relative_path = str(file_path)

    info: dict[str, Any] = {
        "path": str(file_path),
        "relative_path": relative_path,
        "size_bytes": file_path.stat().st_size,
        "line_count": len(text.splitlines()),
        "extension": file_path.suffix.lower(),
    }

    if file_path.suffix.lower() == ".py":
        symbols = _extract_python_symbols(file_path)
        info["type"] = "python"
        info["classes"] = symbols["classes"]
        info["functions"] = symbols["functions"]
        info["module_docstring"] = symbols["module_docstring"]
        info["summary"] = (
            f"Python module with {len(symbols['classes'])} classes and "
            f"{len(symbols['functions'])} top-level functions."
        )
    else:
        info["type"] = "text" if _is_text_file(file_path) else "unknown"
        info["preview"] = "\n".join(text.splitlines()[:10]).strip()
        info["summary"] = "Text-based file preview returned."

    return info


@mcp.tool()
def extract_todos(project_path: str | None = None) -> list[dict[str, Any]]:
    """Extract TODO, FIXME, NOTE, and HACK comments from text files."""
    root = _resolve_root(project_path)
    results: list[dict[str, Any]] = []

    for path in _iter_files(root):
        if not _is_text_file(path):
            continue

        try:
            text = _read_text_file(path)
        except Exception:
            continue

        todos = _extract_todos_from_text(text)
        for item in todos:
            results.append(
                {
                    "file": str(path.relative_to(root)),
                    "line": item["line"],
                    "tag": item["tag"],
                    "text": item["text"],
                }
            )

    return results


@mcp.tool()
def generate_setup_instructions(project_path: str | None = None) -> dict[str, Any]:
    """Generate likely setup and run instructions from common project files."""
    root = _resolve_root(project_path)
    project_type = _detect_project_type(root)

    install_steps: list[str] = []
    run_steps: list[str] = []
    notes: list[str] = []

    # --- Dependency Handling ---
    reqs_path = root / "requirements.txt"
    has_reqs = reqs_path.exists()

    if has_reqs:
        install_steps.append("python -m venv .venv")
        install_steps.append(".venv\\Scripts\\activate  # Windows")
        install_steps.append("source .venv/bin/activate  # macOS/Linux")
        install_steps.append("pip install -r requirements.txt")
        notes.append("Detected requirements.txt")

    if (root / "pyproject.toml").exists():
        notes.append("Detected pyproject.toml")

    if (root / ".env.example").exists():
        notes.append("Copy .env.example to .env and fill in the required values")

    # --- Framework & Entry Point Detection ---
    entry_points = _detect_entry_points(root)
    entry_names = {Path(p).name for p in entry_points}

    # Check requirements content for framework hints
    reqs_content = reqs_path.read_text().lower() if has_reqs else ""
    is_fastapi = "fastapi" in reqs_content
    is_flask = "flask" in reqs_content

    # FastAPI logic
    if is_fastapi:
        notes.append("Detected FastAPI project")
        if "main.py" in entry_names:
            run_steps.append("uvicorn main:app --reload")
        else:
            run_steps.append("uvicorn <entry_file>:app --reload")

    # Flask logic
    elif is_flask:
        notes.append("Detected Flask project")
        run_steps.append("flask run  # or python -m flask run")
        if "app.py" in entry_names:
            notes.append("Standard Flask entry point (app.py) found")

    # Standard Python scripts
    else:
        if "main.py" in entry_names:
            run_steps.append("python main.py")
        if "app.py" in entry_names:
            run_steps.append("python app.py")
        if "manage.py" in entry_names:
            run_steps.append("python manage.py runserver")

    # Fallback
    if not run_steps and project_type == "python":
        run_steps.append(
            "Find the main entry file, then run it with: python <entry_file>.py"
        )

    return {
        "project_root": str(root),
        "project_type": project_type,
        "install_steps": install_steps,
        "run_steps": run_steps,
        "notes": notes,
    }


@mcp.tool()
def generate_readme(project_path: str | None = None) -> str:
    """Generate a short README.md draft grounded in the project structure."""
    root = _resolve_root(project_path)
    summary = summarize_project(str(root))
    setup = generate_setup_instructions(str(root))
    structure = project_structure(str(root))

    title = summary["project_name"]
    project_type = summary["project_type"]
    entry_points = summary["entry_points"]

    features: list[str] = []
    if summary["python_files"] > 0:
        features.append("Python-based codebase")
    if summary["has_readme"]:
        features.append("Existing README detected")
    if entry_points:
        features.append("Runnable entry points detected")

    features_md = (
        "\n".join(f"- {item}" for item in features) or "- Project files detected"
    )
    entry_md = (
        "\n".join(f"- `{ep}`" for ep in entry_points)
        or "- No obvious entry point detected"
    )
    install_md = (
        "\n".join(f"```bash\n{step}\n```" for step in setup["install_steps"])
        or "Add installation steps for this project."
    )
    run_md = (
        "\n".join(f"```bash\n{step}\n```" for step in setup["run_steps"])
        or "Add run commands for this project."
    )
    notes_md = (
        "\n".join(f"- {note}" for note in setup["notes"])
        or "- No extra setup notes detected."
    )

    return f"""
            # {title}

            Short description: this is a {project_type} project.

            ## Features

            {features_md}

            ## Project Structure

            ```text
            {structure}
            Entry Points

            {entry_md}

            Installation

            {install_md}

            Usage

            {run_md}

            Notes

            {notes_md}
            """


@mcp.tool()
def debug_context() -> dict[str, str | bool]:
    """Show the current execution context for debugging root resolution."""
    cwd = Path.cwd().resolve()
    return {
        "cwd": str(cwd),
        "looks_like_project_root": _looks_like_project_root(cwd),
        "server_file": __file__,
    }


if __name__ == "__main__":
    mcp.run()
