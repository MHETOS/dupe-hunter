"""dupe-hunter: find duplicate files by size + hash. Read-only, dry-run."""

from .core import DuplicateGroup, ScanResult, find_duplicates, human_bytes

__version__ = "1.0.0"
__all__ = ["DuplicateGroup", "ScanResult", "find_duplicates", "human_bytes", "__version__"]
