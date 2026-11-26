"""Worker-side read-only streaming SHA-256 & MD5 evidence verifier."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def compute_hashes(file_path: Path, chunk_size: int = 4 * 1024 * 1024) -> dict[str, str | int]:
    """Computes SHA-256 and MD5 without modifying source evidence."""
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"Evidence file not found: {file_path}")
    sha256 = hashlib.sha256()
    md5 = hashlib.md5()
    size = 0
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            sha256.update(chunk)
            md5.update(chunk)
            size += len(chunk)
    return {
        "file": str(file_path.resolve()),
        "size_bytes": size,
        "sha256": sha256.hexdigest(),
        "md5": md5.hexdigest(),
    }


def verify_evidence_hash(file_path: Path, expected_sha256: str) -> tuple[bool, dict]:
    result = compute_hashes(file_path)
    matched = result["sha256"].lower() == expected_sha256.strip().lower()
    result["expected_sha256"] = expected_sha256.strip().lower()
    result["verified"] = matched
    return matched, result


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify forensic evidence SHA-256 before AXIOM launch/resume.")
    parser.add_argument("--file", required=True, type=Path, help="Path to evidence image (read-only)")
    parser.add_argument("--expected-sha256", required=True, help="Expected SHA-256 digest from edge-ingestor")
    args = parser.parse_args()

    matched, payload = verify_evidence_hash(args.file, args.expected_sha256)
    print(json.dumps(payload, indent=2))
    return 0 if matched else 2


if __name__ == "__main__":
    sys.exit(main())
