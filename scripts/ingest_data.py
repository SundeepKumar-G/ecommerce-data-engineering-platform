"""
ingest_data.py
--------------
Ingests e-commerce CSV files from the source directory into the
data/landing/raw/ destination directory.

For each file it:
  - Validates the source file exists, is readable, and is well-formed CSV.
  - Computes a SHA-256 checksum of the source file.
  - Copies the file to the destination (COPIED), skips it if the checksum
    matches an existing destination file (SKIPPED), or replaces it when
    the checksum differs (UPDATED).
  - Appends a record to an ingestion manifest CSV.

Usage:
    python scripts/ingest_data.py
    python scripts/ingest_data.py --source-dir path/to/csv/files
"""

import argparse
import csv
import hashlib
import logging
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Files that must be present in the source directory.
EXPECTED_FILES = [
    "customers.csv",
    "products.csv",
    "orders.csv",
    "order_items.csv",
    "payments.csv",
]

# Destination directory for ingested files.
DESTINATION_DIR = Path("data/landing/raw")

# Path to the append-only ingestion manifest.
MANIFEST_PATH = Path("data/landing/ingestion_manifest.csv")

# Manifest column names, in order.
MANIFEST_COLUMNS = [
    "file_name",
    "file_size_bytes",
    "sha256",
    "ingestion_timestamp",
    "action",
]

# Chunk size used when reading files for checksumming (64 KB).
CHUNK_SIZE = 65536


# ---------------------------------------------------------------------------
# sha256_of_file
# ---------------------------------------------------------------------------

def sha256_of_file(path: Path) -> str:
    """
    Compute the SHA-256 checksum of a file by reading it in chunks.

    Reading in chunks (rather than loading the whole file at once) keeps
    memory usage low regardless of file size.

    Args:
        path: Path to the file to checksum.

    Returns:
        Lowercase hex digest string, e.g. "a3f2...".

    Raises:
        OSError: If the file cannot be opened or read.
    """
    digest = hashlib.sha256()

    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)

    return digest.hexdigest()


# ---------------------------------------------------------------------------
# validate_source_files
# ---------------------------------------------------------------------------

def validate_source_files(src_dir: Path, expected: list) -> None:
    """
    Validate that all expected source CSV files exist, are readable,
    and can be fully parsed without errors.

    Validation rules per file:
      - The file must exist in src_dir.
      - The file must be openable (no permission errors, etc.).
      - The file must be valid UTF-8 throughout.
      - The file must not be empty (must have at least a header row).
      - The header row must not be blank and must itself be valid CSV.
      - Every data row must parse cleanly using Python's CSV parser
        with strict mode enabled.

    All errors are collected across all five files before raising so
    that you see every problem in a single run rather than one at a time.

    Row-number reporting uses reader.line_num, which is the physical line
    number that the CSV parser has consumed from the file at any point in
    time. This means quoted fields that span multiple physical lines are
    counted correctly — reader.line_num reflects physical lines read, not
    logical CSV records returned.

    Args:
        src_dir:  Directory that should contain the CSV files.
        expected: List of filenames to check.

    Raises:
        SystemExit: If any file fails any validation check.
    """
    # --- Step 1: check all five files exist before opening any of them. ---
    missing = [name for name in expected if not (src_dir / name).exists()]
    if missing:
        for name in missing:
            logging.error("Missing source file: %s", src_dir / name)
        sys.exit(1)

    logging.info("All %d expected source files found.", len(expected))

    # --- Step 2: open and stream-parse each file. ---
    errors = []  # Collect all parse errors before deciding whether to exit.

    for name in expected:
        file_path = src_dir / name
        logging.info("Validating: %s", file_path)

        try:
            with open(file_path, newline="", encoding="utf-8") as f:
                # strict=True makes the parser raise csv.Error on malformed
                # quoting or delimiters instead of silently accepting bad data.
                reader = csv.reader(f, strict=True)

                # --- Read the header row. ---
                # Both StopIteration (empty file) and csv.Error (malformed
                # header) are handled here with distinct messages.
                try:
                    header = next(reader)
                except StopIteration:
                    errors.append(
                        f"{name}: file is empty — no header row found"
                    )
                    continue  # No point trying to read data rows.
                except csv.Error as exc:
                    # reader.line_num is 1 here since we failed on the
                    # first physical line.
                    errors.append(
                        f"{name}: CSV parse error in header "
                        f"(line {reader.line_num}): {exc}"
                    )
                    continue

                # Check the header row is not blank.
                if not any(col.strip() for col in header):
                    errors.append(f"{name}: header row is blank")
                    continue

                # --- Stream every data row through the parser. ---
                # The row is parsed and immediately discarded — nothing
                # is accumulated in memory.
                #
                # data_rows_parsed counts successfully completed logical
                # records and is used in the success log message.
                # reader.line_num is reserved for error reporting and
                # reflects physical lines consumed, so it handles quoted
                # fields that span multiple lines correctly.
                data_rows_parsed = 0
                try:
                    for _ in reader:
                        data_rows_parsed += 1
                except csv.Error as exc:
                    errors.append(
                        f"{name}: CSV parse error at physical line "
                        f"{reader.line_num}: {exc}"
                    )
                    continue
                except UnicodeDecodeError as exc:
                    # UnicodeDecodeError can surface here if an invalid byte
                    # sequence appears in the middle of the file (past the
                    # header), because the text codec is applied lazily as
                    # the file is read line by line.
                    errors.append(
                        f"{name}: invalid UTF-8 encoding near physical line "
                        f"{reader.line_num}: {exc}"
                    )
                    continue

        except UnicodeDecodeError as exc:
            # Raised when the very first read (the header) hits an invalid
            # byte sequence — caught separately from the inner block because
            # it occurs outside the csv.reader loop.
            errors.append(
                f"{name}: invalid UTF-8 encoding (while reading header): {exc}"
            )
            continue
        except OSError as exc:
            errors.append(f"{name}: cannot open file: {exc}")
            continue

        logging.info(
            "  OK — header present, %d data rows parsed cleanly.",
            data_rows_parsed,
        )

    if errors:
        for message in errors:
            logging.error("Validation failed — %s", message)
        sys.exit(1)

    logging.info("All source files passed validation.")


# ---------------------------------------------------------------------------
# ingest_file
# ---------------------------------------------------------------------------

def ingest_file(src: Path, dst: Path, src_checksum: str) -> str:
    """
    Copy a single file from src to dst using a safe atomic approach.

    Process:
      1. If the destination exists and its checksum matches the source,
         skip the copy and return "SKIPPED".
      2. Otherwise, copy the source to a temporary file in the destination
         directory (named .<filename>.tmp).
      3. Verify that the temporary file's checksum matches the source.
      4. Replace the destination with the temporary file using os.replace(),
         which is atomic on the same filesystem and works correctly on
         Windows when the destination already exists.
      5. Return "COPIED" (new file) or "UPDATED" (replaced existing file).

    The temporary file is always cleaned up if anything goes wrong.

    Args:
        src:          Path to the source file.
        dst:          Path to the intended destination file.
        src_checksum: Pre-computed SHA-256 hex digest of the source file.

    Returns:
        "COPIED", "SKIPPED", or "UPDATED".

    Raises:
        OSError:      If the copy or rename operation fails.
        RuntimeError: If the temporary file's checksum does not match
                      the source checksum after copying.
    """
    # Determine whether this will be a new file or a replacement.
    destination_exists = dst.exists()

    # If the destination already exists, compare checksums.
    if destination_exists:
        dst_checksum = sha256_of_file(dst)
        if dst_checksum == src_checksum:
            logging.info("  SKIPPED %s — checksum matches destination.", src.name)
            return "SKIPPED"
        logging.info(
            "  Checksum differs for %s — destination will be updated.", src.name
        )

    # Use a dot-prefixed temp filename in the destination directory.
    # Keeping it on the same filesystem as the destination makes
    # os.replace() atomic — it never leaves a half-written destination.
    tmp = dst.parent / f".{dst.name}.tmp"

    try:
        # Copy source → temp file (copy2 preserves file metadata).
        shutil.copy2(src, tmp)

        # Verify the temp file matches the source before replacing.
        tmp_checksum = sha256_of_file(tmp)
        if tmp_checksum != src_checksum:
            raise RuntimeError(
                f"Checksum mismatch after copy for {src.name}: "
                f"expected {src_checksum}, got {tmp_checksum}"
            )

        # Atomically replace the destination.
        # os.replace() is used instead of Path.rename() because on Windows
        # Path.rename() raises FileExistsError when the destination exists.
        os.replace(tmp, dst)

    except Exception:
        # Always remove the temp file if anything went wrong.
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError as cleanup_error:
                logging.warning(
                    "Could not remove temp file %s: %s", tmp, cleanup_error
                )
        raise  # Re-raise the original exception for the caller to handle.

    action = "UPDATED" if destination_exists else "COPIED"
    logging.info("  %s %s", action, src.name)
    return action


# ---------------------------------------------------------------------------
# write_manifest_row
# ---------------------------------------------------------------------------

def write_manifest_row(
    manifest_path: Path,
    file_name: str,
    file_size_bytes: int,
    sha256: str,
    ingestion_timestamp: str,
    action: str,
) -> None:
    """
    Append one row to the ingestion manifest CSV.

    The manifest is append-only — existing rows are never modified or
    deleted. This preserves a full audit trail of every ingestion event
    across all runs.

    If the manifest file does not yet exist, or exists but is empty,
    the header row is written first.

    Args:
        manifest_path:       Path to the manifest CSV file.
        file_name:           Name of the ingested file.
        file_size_bytes:     Size of the source file in bytes.
        sha256:              SHA-256 hex digest of the source file.
        ingestion_timestamp: UTC ISO 8601 timestamp of the ingestion event.
        action:              "COPIED", "SKIPPED", or "UPDATED".

    Raises:
        OSError: If the manifest file cannot be opened or written.
    """
    # Determine whether we need to write the header row.
    write_header = (
        not manifest_path.exists() or manifest_path.stat().st_size == 0
    )

    with open(manifest_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)

        if write_header:
            writer.writeheader()
            logging.info("Created manifest with header: %s", manifest_path)

        writer.writerow({
            "file_name":           file_name,
            "file_size_bytes":     file_size_bytes,
            "sha256":              sha256,
            "ingestion_timestamp": ingestion_timestamp,
            "action":              action,
        })


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> None:
    """
    Entry point for the ingestion script.

    Steps:
      1. Parse command-line arguments.
      2. Configure logging.
      3. Validate the source directory exists.
      4. Validate all five source CSV files.
      5. Create the destination directory if it does not exist.
      6. For each file: compute checksum, ingest, write manifest row.
      7. Log a summary of actions taken.
    """
    # --- Argument parsing ---
    parser = argparse.ArgumentParser(
        description="Ingest e-commerce CSV files into the data landing zone."
    )
    parser.add_argument(
        "--source-dir",
        default="generated",
        help=(
            "Directory containing the source CSV files. "
            "Defaults to 'generated'."
        ),
    )
    args = parser.parse_args()

    # Resolve to an absolute path so the script works regardless of the
    # working directory from which it is called.
    src_dir = Path(args.source_dir).resolve()

    # --- Logging configuration ---
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    logging.info("=" * 60)
    logging.info("E-Commerce Data Ingestion")
    logging.info("Source      : %s", src_dir)
    logging.info("Destination : %s", DESTINATION_DIR.resolve())
    logging.info("Manifest    : %s", MANIFEST_PATH.resolve())
    logging.info("=" * 60)

    # --- Step 1: Validate source directory ---
    if not src_dir.exists():
        logging.error("Source directory does not exist: %s", src_dir)
        sys.exit(1)

    if not src_dir.is_dir():
        logging.error("Source path is not a directory: %s", src_dir)
        sys.exit(1)

    # --- Step 2: Validate all source files before copying anything ---
    validate_source_files(src_dir, EXPECTED_FILES)

    # --- Step 3: Create destination directory ---
    try:
        DESTINATION_DIR.mkdir(parents=True, exist_ok=True)
        logging.info("Destination directory ready: %s", DESTINATION_DIR)
    except OSError as exc:
        logging.error(
            "Cannot create destination directory %s: %s", DESTINATION_DIR, exc
        )
        sys.exit(1)

    # Ensure the manifest's parent directory exists (data/landing/).
    try:
        MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logging.error(
            "Cannot create manifest directory %s: %s", MANIFEST_PATH.parent, exc
        )
        sys.exit(1)

    # --- Step 4: Ingest each file ---
    action_counts = {"COPIED": 0, "SKIPPED": 0, "UPDATED": 0}

    for file_name in EXPECTED_FILES:
        src = src_dir / file_name
        dst = DESTINATION_DIR / file_name

        logging.info("Processing: %s", file_name)

        # Compute source checksum once; reuse it for comparison and manifest.
        try:
            checksum = sha256_of_file(src)
        except OSError as exc:
            logging.error("Cannot read source file %s: %s", src, exc)
            sys.exit(1)

        # Ingest the file (COPIED / SKIPPED / UPDATED).
        try:
            action = ingest_file(src, dst, checksum)
        except RuntimeError as exc:
            logging.error("Copy verification failed for %s: %s", file_name, exc)
            sys.exit(1)
        except OSError as exc:
            logging.error("File operation failed for %s: %s", file_name, exc)
            sys.exit(1)

        # Record the result in the manifest only after a successful operation.
        timestamp = datetime.now(timezone.utc).isoformat()
        file_size = src.stat().st_size

        try:
            write_manifest_row(
                MANIFEST_PATH,
                file_name=file_name,
                file_size_bytes=file_size,
                sha256=checksum,
                ingestion_timestamp=timestamp,
                action=action,
            )
        except OSError as exc:
            logging.error(
                "Cannot write manifest for %s: %s", file_name, exc
            )
            sys.exit(1)

        action_counts[action] += 1

    # --- Step 5: Summary ---
    logging.info("=" * 60)
    logging.info("Ingestion complete.")
    logging.info(
        "  COPIED: %d  SKIPPED: %d  UPDATED: %d",
        action_counts["COPIED"],
        action_counts["SKIPPED"],
        action_counts["UPDATED"],
    )
    logging.info("Manifest: %s", MANIFEST_PATH.resolve())
    logging.info("=" * 60)


if __name__ == "__main__":
    main()
