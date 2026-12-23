"""Report rendering: human text, JSON, and CSV. All read-only output."""

from __future__ import annotations

import csv
import io
import json

from .core import ScanResult, human_bytes


def render_text(result: ScanResult) -> str:
    lines: list[str] = []
    lines.append("dupe-hunter — dry-run report (nothing was deleted or modified)")
    lines.append(
        f"Scanned {result.files_scanned} file(s), "
        f"{human_bytes(result.bytes_scanned)} total."
    )
    if not result.groups:
        lines.append("No duplicates found.")
    else:
        lines.append(
            f"Found {len(result.groups)} duplicate group(s), "
            f"{result.duplicate_files} file(s) involved, "
            f"{human_bytes(result.wasted_bytes)} reclaimable if you keep one copy each."
        )
        for i, group in enumerate(result.groups, 1):
            lines.append("")
            lines.append(
                f"[{i}] {group.count} copies x {human_bytes(group.size)} "
                f"(hash:{group.digest[:16]}…, wasted {human_bytes(group.wasted_bytes)})"
            )
            for path in group.files:
                lines.append(f"    {path}")
    if result.errors:
        lines.append("")
        lines.append(f"Warnings ({len(result.errors)}):")
        for err in result.errors:
            lines.append(f"    {err}")
    return "\n".join(lines) + "\n"


def render_json(result: ScanResult) -> str:
    payload = {
        "tool": "dupe-hunter",
        "dry_run": True,
        "files_scanned": result.files_scanned,
        "bytes_scanned": result.bytes_scanned,
        "duplicate_groups": len(result.groups),
        "duplicate_files": result.duplicate_files,
        "wasted_bytes": result.wasted_bytes,
        "groups": [
            {
                "size_bytes": g.size,
                "digest": g.digest,
                "copies": g.count,
                "wasted_bytes": g.wasted_bytes,
                "files": [str(p) for p in g.files],
            }
            for g in result.groups
        ],
        "errors": result.errors,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def render_csv(result: ScanResult) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["group", "size_bytes", "digest", "copies", "wasted_bytes", "path"])
    for i, group in enumerate(result.groups, 1):
        for path in group.files:
            writer.writerow(
                [i, group.size, group.digest, group.count, group.wasted_bytes, str(path)]
            )
    return buf.getvalue()
