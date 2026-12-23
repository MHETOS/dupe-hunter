# dupe-hunter

**Find duplicate files by size + hash and get a clear dry-run report — it never deletes anything.**

Pure Python standard library, zero dependencies. Point it at a messy Downloads folder, a photo library, or a project tree, and it tells you exactly which files are byte-for-byte identical and how much space you could reclaim — then leaves every decision to you.

## Why

Duplicate finders often ask for a lot of trust: install a heavy app, grant it access to your disk, and hope its "clean" button doesn't remove the wrong copy. dupe-hunter takes the opposite approach:

- **Read-only by design.** There is no delete, move, or rename option — not hidden, not behind a flag. The worst it can do is print a report.
- **Exact, not fuzzy.** Two files are duplicates only if they have the same size *and* the same full SHA-256 hash. Same name, similar content, or same first bytes are not enough.
- **Fast on big trees.** Files are grouped by size first (unique sizes are never read), then large candidates are pre-filtered with a head+tail sample hash, and only the survivors get a full hash.
- **Scriptable.** Text, JSON, and CSV reports, plus meaningful exit codes, so it fits in cron jobs, CI checks, and shell scripts.

## Features

- Recursive scan of one or more files/directories
- Three-stage matching: size → sample hash (first + last 64 KiB) → full hash
- Hash algorithm choice: `sha256` (default), `sha1`, `md5`, `blake2b`
- Reports in text, JSON, or CSV, to stdout or a file (`-o`)
- Filters: `--min-size`, `--ext` (repeatable), `--include-empty`, `--include-hidden`, `--exclude DIRNAME`
- Sensible defaults: hidden files skipped; `.git`, `node_modules`, `__pycache__`, `.venv`, `venv` always skipped; symlinked files skipped unless `--follow-symlinks`; symlinked directories never entered (no cycles, no double counting)
- Unreadable files are reported as warnings instead of crashing the scan
- Exit codes: `0` no duplicates, `1` duplicates found, `2` usage/path error

## Quickstart

Requires Python 3.10+. No installation or dependencies needed:

```bash
git clone https://github.com/MHETOS/dupe-hunter.git
cd dupe-hunter
python3 -m dupe_hunter ~/Downloads
```

Or install it as a command:

```bash
pip install .
dupe-hunter ~/Pictures ~/Documents --format json -o report.json
```

Useful variations:

```bash
# Only PDFs and images, at least 100 KB each
python3 -m dupe_hunter ~/Documents --ext .pdf --ext .jpg --min-size 102400

# Machine-readable report for a script
python3 -m dupe_hunter /data --format csv > duplicates.csv
echo "exit code: $?"   # 1 means duplicates were found
```

## Example output

```console
$ python3 -m dupe_hunter /tmp/dupe-demo
dupe-hunter — dry-run report (nothing was deleted or modified)
Scanned 5 file(s), 148.5 KiB total.
Found 2 duplicate group(s), 4 file(s) involved, 74.2 KiB reclaimable if you keep one copy each.

[1] 2 copies x 50.8 KiB (hash:6fa34b51a6ebb198…, wasted 50.8 KiB)
    /tmp/dupe-demo/backup/vacances-copie.jpg
    /tmp/dupe-demo/photos/vacances.jpg

[2] 2 copies x 23.4 KiB (hash:f65dc2d3be8d4928…, wasted 23.4 KiB)
    /tmp/dupe-demo/backup/rapport-final.pdf
    /tmp/dupe-demo/docs/rapport.pdf
```

Groups are sorted by reclaimable space, biggest first. The CSV format emits one row per file (`group,size_bytes,digest,copies,wasted_bytes,path`), and JSON includes the same data plus scan totals and warnings.

## How it works

1. **Walk** the given paths, applying the filters, and group files by exact byte size.
2. **Sample-hash** same-size files larger than 128 KiB (first + last 64 KiB) to split groups cheaply. A test covers the tricky case: same head and tail, different middle — the full hash correctly separates them.
3. **Full-hash** the remaining candidates. Only identical size + identical full hash is reported.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

11 tests, all using temporary files: exact duplicates across subdirectories, same-size/different-content, the same-head-and-tail trap, empty files, filters, hidden/excluded directories, symlinks, JSON/CSV/text reports, CLI exit codes, and a guarantee that scanning deletes nothing.

## Tech

- Python 3.10+, standard library only (`hashlib`, `argparse`, `pathlib`, `csv`, `json`)
- Packaged with `pyproject.toml`; console entry point `dupe-hunter`

## Roadmap

- [ ] Hardlink awareness (same inode reported separately from true copies)
- [ ] `--max-depth` and progress output for very large trees
- [ ] Optional near-duplicate detection for images (perceptual hashing), clearly separated from exact matching
- [ ] Windows long-path and locked-file handling notes

## License

MIT — see [LICENSE](LICENSE). © 2026 WAHBI Mohamed Amine.
