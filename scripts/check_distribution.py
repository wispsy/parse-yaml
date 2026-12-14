"""Build and smoke-test the source and wheel distributions."""

from __future__ import annotations

import argparse
from email.parser import BytesParser
import hashlib
import json
import os
import subprocess
import tarfile
import tempfile
import tomllib
import venv
import zipfile
from pathlib import Path

PROJECT = tomllib.loads(Path(__file__).resolve().parents[1].joinpath("pyproject.toml").read_text(encoding="utf-8"))["project"]
NAME = PROJECT["name"]
VERSION = PROJECT["version"]


def _metadata_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if line.startswith(("Name:", "Version:", "Requires-Dist:")):
            key, value = line.split(":", 1)
            fields[key] = value.strip()
    return fields


def _verify_metadata(metadata: str, artifact: Path) -> None:
    fields = _metadata_fields(metadata)
    if fields.get("Name") != NAME or fields.get("Version") != VERSION:
        raise SystemExit(f"{artifact.name} has unexpected package metadata: {fields}")
    msg = BytesParser().parsebytes(metadata.encode("utf-8"))
    readme = Path(__file__).resolve().parents[1] / PROJECT["readme"]
    if msg.get_payload(decode=True).decode("utf-8").strip() != readme.read_text(encoding="utf-8").strip():
        raise SystemExit(f"{artifact.name} has unexpected packaged README")
    if "Requires-Dist" in fields:
        raise SystemExit(f"{artifact.name} declares runtime dependencies")


def main() -> None:
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument("--tag", default="")
    argument_parser.add_argument("--output-dir", required=True, type=Path)
    argument_parser.add_argument("--frontend", choices=("uv", "ev"), default="ev")
    argument_parser.add_argument("--receipt", type=Path)
    args = argument_parser.parse_args()
    if args.tag and args.tag != f"v{VERSION}":
        raise SystemExit(
            f"release tag {args.tag!r} does not match package version v{VERSION}"
        )

    output_dir = args.output_dir.resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise SystemExit("Artifact output directory must be fresh or empty")
    output_dir.mkdir(parents=True, exist_ok=True)

    commit = None
    if args.receipt:
        if subprocess.check_output(["git", "status", "--porcelain"], text=True).strip():
            raise SystemExit("A release receipt requires a clean source commit")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    build = ["ev", "build", "--backend", "declared", "--dist"] if args.frontend == "ev" else ["uv", "build", "--out-dir"]
    subprocess.run([*build, str(output_dir)], check=True)
    wheels = sorted(output_dir.glob("parse_yaml-*.whl"))
    sdists = sorted(output_dir.glob("parse_yaml-*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise SystemExit("expected exactly one parse-yaml wheel and source distribution")

    wheel = wheels[0]
    with zipfile.ZipFile(wheel) as archive:
        members = archive.namelist()
        package_metadata = next(
            (member for member in members if member.endswith(".dist-info/METADATA")),
            None,
        )
        if "parse_yaml/__init__.py" not in members or package_metadata is None:
            raise SystemExit(f"{wheel.name} is missing the package or wheel metadata")
        _verify_metadata(archive.read(package_metadata).decode("utf-8"), wheel)

    sdist = sdists[0]
    with tarfile.open(sdist, "r:gz") as archive:
        members = archive.getnames()
        package_source = next(
            (member for member in members if member.endswith("/src/parse_yaml/__init__.py")),
            None,
        )
        package_metadata = next(
            (member for member in members if member.endswith("/PKG-INFO")),
            None,
        )
        if package_source is None or package_metadata is None:
            raise SystemExit(f"{sdist.name} is missing the package or source metadata")
        metadata_file = archive.extractfile(package_metadata)
        if metadata_file is None:
            raise SystemExit(f"{sdist.name} has unreadable source metadata")
        _verify_metadata(metadata_file.read().decode("utf-8"), sdist)

    with tempfile.TemporaryDirectory(prefix="parse-yaml-install-") as directory:
        for artifact in (wheel, sdist):
            environment = Path(directory) / artifact.suffix[1:]
            venv.EnvBuilder(with_pip=True).create(environment)
            python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            subprocess.run(
                [str(python), "-m", "pip", "install", "--no-deps", str(artifact)],
                check=True,
            )
            subprocess.run(
                [
                    str(python),
                    "-c",
                    "from parse_yaml import parse; "
                    "assert parse('answer: 42\\n').value == {'answer': 42}",
                ],
                check=True,
            )

    if args.receipt:
        report = {"commit": commit, "version": VERSION, "sha256": {
            artifact.name: hashlib.sha256(artifact.read_bytes()).hexdigest()
            for artifact in (wheel, sdist)
        }}
        args.receipt.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {sdist.name} and {wheel.name}")


if __name__ == "__main__":
    main()
