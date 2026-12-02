from __future__ import annotations

import fnmatch
from pathlib import Path


def normalize_path(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def is_protected(path: str, protected_paths: list[str] | tuple[str, ...]) -> bool:
    normalized = normalize_path(path)
    for pattern in protected_paths:
        candidate = normalize_path(pattern)
        if candidate.endswith("/"):
            if normalized.startswith(candidate):
                return True
        elif fnmatch.fnmatch(normalized, candidate):
            return True
    return False


def protected_matches(paths: list[str], protected_paths: list[str] | tuple[str, ...]) -> list[str]:
    return [path for path in paths if is_protected(path, protected_paths)]


def ensure_within_workspace(workspace: Path, relative_path: str) -> Path:
    candidate = (workspace / relative_path).resolve()
    root = workspace.resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError(f"Path escapes workspace: {relative_path}")
    return candidate
