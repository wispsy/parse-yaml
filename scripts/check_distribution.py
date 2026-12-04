"""Build and smoke-test the source and wheel distributions."""

from __future__ import annotations

import argparse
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
    if "Requires-Dist" in fields:
        raise SystemExit(f"{artifact.name} declares runtime dependencies")


def main() -> None:
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument("--tag", default="")
    argument_parser.add_argument("--output-dir", required=True, type=Path)
    args = argument_parser.parse_args()
    if args.tag and args.tag != f"v{VERSION}":
        raise SystemExit(
            f"release tag {args.tag!r} does not match package version v{VERSION}"
        )

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run(["uv", "build", "--out-dir", str(output_dir)], check=True)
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
        environment = Path(directory) / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run(
            [str(python), "-m", "pip", "install", "--no-index", "--no-deps", str(wheel)],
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

    print(f"Verified {sdist.name} and {wheel.name}")


if __name__ == "__main__":
    main()
