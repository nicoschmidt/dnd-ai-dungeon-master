"""`validate-adventure <package-dir>`: check an adventure package, both layers.

Prints every finding, one per line, and exits 1 if there is any; prints one
line and exits 0 if the package is valid. Exits 2 when the directory does not
exist. The private content repository runs it in its own CI
(docs/adventure-package.md, Validation).
"""

import argparse
import sys
from pathlib import Path

from .models import SCHEMA_VERSION
from .package import validate_package


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="validate-adventure",
        description=f"Check an adventure package against schema {SCHEMA_VERSION}.",
    )
    parser.add_argument("package", type=Path, help="the package directory, holding adventure.json")
    args = parser.parse_args(argv)

    root: Path = args.package
    if not root.is_dir():
        print(f"{root}: not a directory", file=sys.stderr)
        return 2
    findings = validate_package(root)
    for finding in findings:
        print(f"{root.as_posix().rstrip('/')}/{finding}")
    if findings:
        print(f"\n{len(findings)} finding(s) in {root}", file=sys.stderr)
        return 1
    print(f"{root}: a valid adventure package (schema {SCHEMA_VERSION})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
