"""Core duplicate-finding logic for dupe-hunter.

Strategy (fast first, exact last):
  1. Walk the tree and group files by exact byte size. Files with a unique
     size cannot have a duplicate, so they are never read.
  2. For same-size candidates larger than the sample window, hash a sample
     (first + last chunk) to split the group cheaply.
  3. Hash the full contents of the remaining candidates. Only files with an
     identical size *and* an identical full hash are reported as duplicates.

This module never deletes, moves, or modifies anything. It only reads.
"""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, Sequence

SAMPLE_BYTES = 64 * 1024
READ_CHUNK = 1024 * 1024
DEFAULT_EXCLUDE_DIRS = frozenset({".git", "__pycache__", "node_modules", ".venv", "venv"})


@dataclass(frozen=True)
class FileEntry:
    path: Path
    size: int


@dataclass
class DuplicateGroup:
    size: int
    digest: str
    files: list[Path] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.files)

    @property
    def wasted_bytes(self) -> int:
        """Bytes reclaimable if all but one copy were removed (by hand)."""
        return self.size * max(0, len(self.files) - 1)


@dataclass
class ScanResult:
    groups: list[DuplicateGroup]
    files_scanned: int
    bytes_scanned: int
    errors: list[str]

    @property
    def duplicate_files(self) -> int:
        return sum(g.count for g in self.groups)

    @property
    def wasted_bytes(self) -> int:
        return sum(g.wasted_bytes for g in self.groups)


def _is_hidden(path: Path) -> bool:
    return any(part.startswith(".") and part not in (".", "..") for part in path.parts)


def iter_files(
    roots: Sequence[Path],
    *,
    min_size: int = 1,
    include_empty: bool = False,
    include_hidden: bool = False,
    follow_symlinks: bool = False,
    exclude_dirs: Iterable[str] = DEFAULT_EXCLUDE_DIRS,
    extensions: Iterable[str] | None = None,
    errors: list[str] | None = None,
) -> Iterator[FileEntry]:
    """Yield regular files under *roots* matching the filters.

    Symlinked files are skipped unless *follow_symlinks* is set, and symlinked
    directories are never descended into (avoids cycles and double counting).
    """
    excluded = set(exclude_dirs)
    exts = None
    if extensions:
        exts = {e.lower() if e.startswith(".") else "." + e.lower() for e in extensions}
    threshold = 0 if include_empty else max(1, min_size)

    for root in roots:
        root = Path(root)
        if root.is_file() and not root.is_symlink():
            candidates = [root]
            for path in candidates:
                entry = _entry_for(path, threshold, exts, errors)
                if entry:
                    yield entry
            continue
        if not root.is_dir():
            if errors is not None:
                errors.append(f"not a file or directory: {root}")
            continue
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            current = Path(dirpath)
            kept = []
            for name in dirnames:
                full = current / name
                if name in excluded:
                    continue
                if full.is_symlink():
                    continue
                if not include_hidden and name.startswith("."):
                    continue
                kept.append(name)
            dirnames[:] = sorted(kept)
            for name in sorted(filenames):
                path = current / name
                if not include_hidden and name.startswith("."):
                    continue
                if path.is_symlink() and not follow_symlinks:
                    continue
                entry = _entry_for(path, threshold, exts, errors)
                if entry:
                    yield entry


def _entry_for(path: Path, threshold: int, exts, errors) -> FileEntry | None:
    if exts is not None and path.suffix.lower() not in exts:
        return None
    try:
        size = path.stat().st_size
    except OSError as exc:
        if errors is not None:
            errors.append(f"cannot stat {path}: {exc.strerror or exc}")
        return None
    if size < threshold:
        return None
    return FileEntry(path=path, size=size)


def sample_digest(path: Path, size: int, algorithm: str = "sha256") -> str:
    """Hash the first and last SAMPLE_BYTES of a file (cheap pre-filter)."""
    h = hashlib.new(algorithm)
    with open(path, "rb") as fh:
        head = fh.read(SAMPLE_BYTES)
        h.update(head)
        if size > SAMPLE_BYTES:
            fh.seek(max(SAMPLE_BYTES, size - SAMPLE_BYTES))
            h.update(fh.read(SAMPLE_BYTES))
    return h.hexdigest()


def full_digest(path: Path, algorithm: str = "sha256") -> str:
    h = hashlib.new(algorithm)
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(READ_CHUNK)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def find_duplicates(
    roots: Sequence[Path],
    *,
    min_size: int = 1,
    include_empty: bool = False,
    include_hidden: bool = False,
    follow_symlinks: bool = False,
    exclude_dirs: Iterable[str] = DEFAULT_EXCLUDE_DIRS,
    extensions: Iterable[str] | None = None,
    algorithm: str = "sha256",
) -> ScanResult:
    """Scan *roots* and return groups of byte-identical files. Read-only."""
    if algorithm not in hashlib.algorithms_guaranteed:
        raise ValueError(f"unsupported hash algorithm: {algorithm!r}")

    errors: list[str] = []
    by_size: dict[int, list[FileEntry]] = defaultdict(list)
    files_scanned = 0
    bytes_scanned = 0
    for entry in iter_files(
        roots,
        min_size=min_size,
        include_empty=include_empty,
        include_hidden=include_hidden,
        follow_symlinks=follow_symlinks,
        exclude_dirs=exclude_dirs,
        extensions=extensions,
        errors=errors,
    ):
        by_size[entry.size].append(entry)
        files_scanned += 1
        bytes_scanned += entry.size

    groups: list[DuplicateGroup] = []
    for size, entries in by_size.items():
        if len(entries) < 2:
            continue
        # Stage 2: sample hash for big files; small files go straight to full.
        buckets: dict[str, list[FileEntry]] = defaultdict(list)
        for entry in entries:
            if size <= 2 * SAMPLE_BYTES:
                buckets["__small__"].append(entry)
                continue
            try:
                buckets[sample_digest(entry.path, size, algorithm)].append(entry)
            except OSError as exc:
                errors.append(f"cannot read {entry.path}: {exc.strerror or exc}")
        # Stage 3: full hash decides.
        for bucket in buckets.values():
            if len(bucket) < 2:
                continue
            by_digest: dict[str, list[Path]] = defaultdict(list)
            for entry in bucket:
                try:
                    digest = full_digest(entry.path, algorithm)
                except OSError as exc:
                    errors.append(f"cannot read {entry.path}: {exc.strerror or exc}")
                    continue
                by_digest[digest].append(entry.path)
            for digest, paths in by_digest.items():
                if len(paths) >= 2:
                    groups.append(
                        DuplicateGroup(size=size, digest=digest, files=sorted(paths))
                    )

    groups.sort(key=lambda g: (-g.wasted_bytes, -g.size, g.digest))
    return ScanResult(
        groups=groups,
        files_scanned=files_scanned,
        bytes_scanned=bytes_scanned,
        errors=errors,
    )


def human_bytes(n: int) -> str:
    value = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{n} B"  # pragma: no cover
