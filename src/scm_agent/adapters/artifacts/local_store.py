from __future__ import annotations

import hashlib
from pathlib import Path

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.errors import PolicyError
from scm_agent.domain.models import utc_now


def _safe_name(name: str) -> str:
    candidate = Path(name)
    if candidate.is_absolute() or ".." in candidate.parts or len(candidate.parts) != 1:
        raise PolicyError("Artifact name must be a single relative path segment")
    if not candidate.name or candidate.name in {".", ".."}:
        raise PolicyError("Artifact name is invalid")
    return candidate.name


def _kind_for(name: str) -> str:
    lower = name.lower()
    if "check" in lower:
        return "check_log"
    if "diff" in lower:
        return "diff"
    if "report" in lower:
        return "report"
    return "sandbox_log"


class LocalArtifactStore:
    def __init__(self, root: Path, store: SqliteStore | None = None) -> None:
        self._root = root
        self._store = store
        self._root.mkdir(parents=True, exist_ok=True)

    def write_text(self, run_id: str, name: str, content: str) -> str:
        safe_name = _safe_name(name)
        run_dir = self._root / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / safe_name
        path.write_text(content, encoding="utf-8")
        relative = f"{run_id}/{safe_name}"
        if self._store is not None:
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            self._store.add_artifact(
                artifact_id=f"{run_id}:{safe_name}",
                run_id=run_id,
                kind=_kind_for(safe_name),
                relative_path=relative,
                sha256=digest,
                size_bytes=len(content.encode("utf-8")),
            )
        return relative

    def read_text(self, run_id: str, relative_path: str) -> str:
        candidate = (self._root / relative_path).resolve()
        root = self._root.resolve()
        if root not in candidate.parents and candidate != root:
            raise PolicyError("Artifact path escapes the artifact root")
        return candidate.read_text(encoding="utf-8")

    def delete_run(self, run_id: str) -> None:
        run_dir = self._root / run_id
        if not run_dir.exists():
            return
        for child in sorted(run_dir.rglob("*"), reverse=True):
            if child.is_file():
                child.unlink()
            elif child.is_dir():
                child.rmdir()
        run_dir.rmdir()


def default_artifact_store(root: Path) -> LocalArtifactStore:
    return LocalArtifactStore(root)


def artifact_timestamp() -> str:
    return utc_now()
