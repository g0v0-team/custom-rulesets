#!/usr/bin/env python3
"""Attach resource package metadata to the generated ruleset version file.

Reads the resource package zips produced by ``scripts/package-ruleset.py`` and
records the size and SHA-256 of each published package in the server's
``custom_ruleset_version_hash.json`` alongside the assembly name. The server
advertises and validates packages using these fields, so rulesets whose resource
packaging failed (no zip) simply keep having no package entry.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

MANIFEST_NAME = "manifest.json"
CHUNK_SIZE = 64 * 1024


class MetadataError(Exception):
    """Raised when the package metadata cannot be attached safely."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(zip_path: Path) -> dict[str, object]:
    try:
        with zipfile.ZipFile(zip_path) as archive:
            if MANIFEST_NAME not in archive.namelist():
                raise MetadataError(f"{zip_path} has no {MANIFEST_NAME}")
            data = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
    except (OSError, zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MetadataError(f"Could not read {MANIFEST_NAME} from {zip_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise MetadataError(f"{MANIFEST_NAME} in {zip_path} is not an object")
    return data


def collect_packages(packages_root: Path) -> list[tuple[str, str, dict[str, object]]]:
    if not packages_root.is_dir():
        return []

    packages: list[tuple[str, str, dict[str, object]]] = []
    seen: set[tuple[str, str]] = set()

    for zip_path in sorted(packages_root.rglob("*.zip")):
        if not zip_path.is_file():
            continue

        manifest = read_manifest(zip_path)
        ruleset_id = manifest.get("rulesetId")
        assembly_name = manifest.get("assemblyName")
        version = manifest.get("version")
        if not isinstance(ruleset_id, str) or not isinstance(assembly_name, str) or not isinstance(version, str):
            raise MetadataError(f"{zip_path} manifest is missing rulesetId, assemblyName or version")

        key = (ruleset_id.casefold(), version)
        if key in seen:
            raise MetadataError(f"Duplicate resource package for {ruleset_id} {version}")
        seen.add(key)

        packages.append(
            (
                ruleset_id,
                version,
                {
                    "assemblyName": assembly_name,
                    "size": zip_path.stat().st_size,
                    "sha256": file_sha256(zip_path),
                },
            )
        )

    return packages


def update_metadata(metadata_path: Path, packages: list[tuple[str, str, dict[str, object]]]) -> None:
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MetadataError(f"Could not read {metadata_path}: {exc}") from exc

    if not isinstance(metadata, dict):
        raise MetadataError(f"{metadata_path} is not an object")

    entries = {key.casefold(): key for key in metadata if isinstance(key, str)}

    for ruleset_id, version, package in packages:
        key = entries.get(ruleset_id.casefold())
        if key is None:
            print(f"warning: no metadata entry for package ruleset {ruleset_id!r}", file=sys.stderr)
            continue

        entry = metadata[key]
        if not isinstance(entry, dict):
            raise MetadataError(f"Metadata entry for {key!r} is not an object")

        versions = entry.get("versions")
        if not isinstance(versions, dict) or version not in versions:
            print(f"warning: {key} has no registered version {version}, skipping package metadata", file=sys.stderr)
            continue

        assembly_name = package["assemblyName"]
        assert isinstance(assembly_name, str)
        entry["assembly-name"] = assembly_name

        packages_entry = entry.get("packages")
        if not isinstance(packages_entry, dict):
            packages_entry = {}
            entry["packages"] = packages_entry

        packages_entry[version] = {"size": package["size"], "sha256": package["sha256"]}

    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--metadata", required=True, type=Path, help="Path to custom_ruleset_version_hash.json")
    parser.add_argument("--packages-root", required=True, type=Path, help="Directory containing release package zips")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    try:
        update_metadata(args.metadata, collect_packages(args.packages_root))
    except MetadataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
