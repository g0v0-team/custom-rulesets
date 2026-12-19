#!/usr/bin/env python3
"""Package a published ruleset DLL together with its satellite resource assemblies.

The generated zip archive contains only ruleset-owned files from the publish output:

  - ``<AssemblyName>.dll`` at the archive root (the main ruleset assembly);
  - ``<culture>/<AssemblyName>.resources.dll`` for every localized resource assembly;
  - ``manifest.json`` with version, dependency and per-file hash information.

Shared dependencies (``osu.Game.dll``, ``osu.Framework.dll`` and friends), ``deps.json``,
symbols and other publish output are intentionally excluded: the game client already
provides its own framework assemblies and only loads the ruleset assembly and its
satellite resource assemblies from the rulesets directory.

The archive is written deterministically (fixed timestamps, sorted entries) so rebuilding
the same publish output yields the same zip bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

CULTURE_PATTERN = re.compile(r"^[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*$")
VERSION_PATTERN = re.compile(r"[^A-Za-z0-9._+-]")
FIXED_ZIP_DATE_TIME = (1980, 1, 1, 0, 0, 0)
MANIFEST_NAME = "manifest.json"
SCHEMA_VERSION = 1


class PackagingError(Exception):
    """Raised when the publish output cannot be packaged safely."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_pe_assembly(path: Path) -> bytes:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise PackagingError(f"Could not read {path}: {exc}") from exc

    if len(data) < 2 or data[:2] != b"MZ":
        raise PackagingError(f"{path} is not a PE assembly (missing MZ header)")

    return data


def detect_osu_game_version(build_dir: Path, assembly_name: str) -> str | None:
    """Read the referenced ppy.osu.Game version from the published deps.json, if present."""

    deps_path = build_dir / f"{assembly_name}.deps.json"
    if not deps_path.is_file():
        return None

    try:
        deps = json.loads(deps_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None

    libraries = deps.get("libraries")
    if not isinstance(libraries, dict):
        return None

    for key in libraries:
        name, _, version = key.partition("/")
        if name.lower() == "ppy.osu.game" and version:
            return version

    return None


def collect_resources(build_dir: Path, satellite_name: str) -> list[tuple[str, str, bytes]]:
    """Return ``(culture, archive_path, contents)`` for every satellite assembly.

    Only the standard layout ``<culture>/<AssemblyName>.resources.dll`` directly inside the
    publish directory is accepted. Flattened or nested layouts are rejected because the
    runtime probes satellite assemblies by culture subdirectory.
    """

    resources: list[tuple[str, str, bytes]] = []
    seen_cultures: dict[str, str] = {}

    for path in sorted(build_dir.rglob(satellite_name), key=lambda p: p.relative_to(build_dir).as_posix()):
        if not path.is_file():
            continue

        relative = path.relative_to(build_dir)
        if len(relative.parts) != 2:
            raise PackagingError(
                f"Unexpected satellite assembly layout: {relative.as_posix()} "
                f"(expected <culture>/{satellite_name})"
            )

        culture = relative.parts[0]
        if not CULTURE_PATTERN.fullmatch(culture):
            raise PackagingError(f"Invalid culture directory name: {culture!r}")

        folded = culture.casefold()
        if folded in seen_cultures:
            other = seen_cultures[folded]
            if other != culture:
                raise PackagingError(
                    f"Conflicting culture directories differing only by case: {other!r} and {culture!r}"
                )
            raise PackagingError(f"Duplicate satellite assembly for culture {culture!r}")
        seen_cultures[folded] = culture

        resources.append((culture, relative.as_posix(), read_pe_assembly(path)))

    return resources


def build_manifest(
    ruleset_id: str,
    assembly_name: str,
    version: str,
    osu_game_version: str | None,
    repository: str,
    upstream_commit: str,
    main_dll: bytes,
    resources: list[tuple[str, str, bytes]],
) -> dict[str, object]:
    manifest: dict[str, object] = {
        "schemaVersion": SCHEMA_VERSION,
        "rulesetId": ruleset_id,
        "assemblyName": assembly_name,
        "version": version,
        "osuGameVersion": osu_game_version,
    }

    if repository:
        manifest["upstreamRepository"] = repository
    if upstream_commit:
        manifest["upstreamCommit"] = upstream_commit

    manifest["mainAssembly"] = {
        "path": f"{assembly_name}.dll",
        "size": len(main_dll),
        "sha256": sha256_bytes(main_dll),
    }
    manifest["resources"] = [
        {
            "path": archive_path,
            "culture": culture,
            "size": len(contents),
            "sha256": sha256_bytes(contents),
        }
        for culture, archive_path, contents in resources
    ]

    return manifest


def write_zip_entry(archive: zipfile.ZipFile, archive_path: str, contents: bytes) -> None:
    info = zipfile.ZipInfo(archive_path, date_time=FIXED_ZIP_DATE_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, contents)


def package(args: argparse.Namespace) -> int:
    build_dir: Path = args.build_dir
    output_dir: Path = args.output_dir
    dll_name: str = args.dll

    if Path(dll_name).name != dll_name or not dll_name.lower().endswith(".dll"):
        raise PackagingError(f"Invalid --dll value: {dll_name!r}")
    if not build_dir.is_dir():
        raise PackagingError(f"Build directory not found: {build_dir}")

    assembly_name = dll_name[:-4]
    main_path = build_dir / dll_name
    if not main_path.is_file():
        raise PackagingError(f"Main ruleset assembly not found: {main_path}")

    main_dll = read_pe_assembly(main_path)
    satellite_name = f"{assembly_name}.resources.dll"
    resources = collect_resources(build_dir, satellite_name)
    osu_game_version = detect_osu_game_version(build_dir, assembly_name)
    manifest = build_manifest(
        ruleset_id=args.ruleset_id,
        assembly_name=assembly_name,
        version=args.version,
        osu_game_version=osu_game_version,
        repository=args.repository,
        upstream_commit=args.upstream_commit,
        main_dll=main_dll,
        resources=resources,
    )
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    safe_version = VERSION_PATTERN.sub("_", args.version)
    zip_name = f"{assembly_name}-{safe_version}.zip"
    output_dir.mkdir(parents=True, exist_ok=True)
    zip_path = output_dir / zip_name
    temporary_path = zip_path.with_name(zip_path.name + ".tmp")

    with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        write_zip_entry(archive, dll_name, main_dll)
        for _, archive_path, contents in resources:
            write_zip_entry(archive, archive_path, contents)
        write_zip_entry(archive, MANIFEST_NAME, manifest_bytes)

    temporary_path.replace(zip_path)

    zip_bytes = zip_path.read_bytes()
    print(
        f"Packaged {args.ruleset_id}: {zip_path} "
        f"({len(resources)} resource assemblies, {len(zip_bytes)} bytes, sha256={sha256_bytes(zip_bytes)})"
    )

    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build-dir", required=True, type=Path, help="dotnet publish output directory")
    parser.add_argument("--dll", required=True, help="Main ruleset assembly file name, e.g. osu.Game.Rulesets.Tau.dll")
    parser.add_argument("--ruleset-id", required=True, help="Ruleset identifier from the build matrix, e.g. tau")
    parser.add_argument("--version", required=True, help="Ruleset release version stamped into the assembly")
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory to write the resource package zip to")
    parser.add_argument("--repository", default="", help="Upstream repository (owner/name), recorded in the manifest")
    parser.add_argument("--upstream-commit", default="", help="Upstream commit SHA, recorded in the manifest")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    try:
        return package(args)
    except PackagingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
