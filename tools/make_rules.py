#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
r"""Produces Canonical Rule Source files from geo databases and user rules.

Two modes:

  --select KIND:TAG   ad-hoc: read categories from the given databases and merge
                      them with any `--extra` rule files into one output file, or
                      one file per selection under `--output-dir`.
  --all               read `config/*-tags.txt` and `config/rules.toml`, then emit
                      the same upstream/overlay/authored rules that `build.sh`
                      compiles, one `.rules` file per artifact.

Examples:

  # One site category -> one reviewable file.
  python3 tools/make_rules.py \
      --geosite .cache/geosite.dat --select geosite:cn -o /tmp/geosite-cn.rules

  # Combine site + IP categories and a user file into one mixed rule set.
  python3 tools/make_rules.py \
      --geosite .cache/geosite.dat --geoip .cache/geoip.dat \
      --select geosite:cn --select geoip:cn \
      --extra rules/company.extra.rules --name company-cn \
      -o /tmp/company-cn.rules

  # Emit every configured artifact as its own reviewable file.
  python3 tools/make_rules.py --all --output-dir /tmp/rules

This script writes `.rules` text only. Compile it with `daer-drb compile` (or use
`scripts/build.sh` when you want the release artifacts).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = SCRIPT_DIR.parent
KINDS = ("geosite", "geoip")

sys.path.insert(0, str(SCRIPT_DIR))
import merge_rules  # noqa: E402  (same directory, imported after sys.path setup)


def fail(message: str) -> NoReturn:
    raise SystemExit(f"error: {message}")


def parse_selection(value: str) -> tuple[str, str]:
    kind, separator, tag = value.partition(":")
    kind = kind.strip()
    tag = tag.strip()
    if not separator or kind not in KINDS or not tag:
        fail(f"--select expects KIND:TAG with KIND in {', '.join(KINDS)}; got {value!r}")
    return kind, tag


def database_for(kind: str, args: argparse.Namespace, root: Path) -> Path:
    configured = args.geosite if kind == "geosite" else args.geoip
    return (configured or root / ".cache" / f"{kind}.dat").resolve()


def generate_base(kind: str, tag: str, database: Path) -> list[str]:
    if not database.is_file():
        fail(
            f"{kind} database not found: {database}\n"
            f"       download it with scripts/build.sh or pass --{kind} <path>"
        )
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_DIR / "dat_to_rules.py"),
            "--kind",
            kind,
            "--dat",
            str(database),
            "--code",
            tag,
            "--output",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no output"
        fail(f"{kind}:{tag} could not be read from {database}:\n       {detail}")
    return result.stdout.splitlines()


def plan_entries(root: Path, config: Path | None) -> list[tuple[str, str, str, str]]:
    command = [sys.executable, str(SCRIPT_DIR / "rule_plan.py"), "--root", str(root)]
    if config:
        command += ["--config", str(config)]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no output"
        fail(f"rule plan failed:\n       {detail}")

    entries: list[tuple[str, str, str, str]] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        fields = line.split("\t")
        if len(fields) != 4:
            fail(f"rule plan returned a malformed line: {line!r}")
        kind, tag, mode, source = fields
        entries.append((kind, tag, mode, source))
    if not entries:
        fail("the rule plan is empty; check config/*-tags.txt")
    return entries


def write_output(destination: Path, text: str) -> None:
    if destination == Path("-"):
        try:
            sys.stdout.write(text)
            sys.stdout.flush()
        except BrokenPipeError:
            # The consumer closed the pipe (e.g. `| head`); not an error.
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
            raise SystemExit(0) from None
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8")


def extra_overlays(paths: list[Path]) -> list[tuple[str, list[str]]]:
    overlays = []
    for path in paths:
        lines = merge_rules.read_lines(path)
        overlays.append((f"extra: {path.name}", lines))
    return overlays


def emit_selected(args: argparse.Namespace, root: Path, selections: list[tuple[str, str]]) -> None:
    extras = extra_overlays(args.extra)
    if args.output is not None and len(selections) > 1 and not args.name:
        fail("pass --name when merging multiple --select entries into one file")
    if args.output_dir is not None and args.name:
        fail("--name is only valid with --output")

    bases = [
        (f"{kind}:{tag}", generate_base(kind, tag, database_for(kind, args, root)))
        for kind, tag in selections
    ]

    if args.output is not None:
        first_label, first_lines = bases[0]
        merged_overlays = [
            (f"source: {label}", lines) for label, lines in bases[1:]
        ] + extras
        name = args.name or merge_rules.header_name(first_lines) or "combined"
        write_output(
            args.output,
            merge_rules.merge_lines(first_label, first_lines, merged_overlays, name),
        )
        return

    assert args.output_dir is not None
    for (kind, tag), (label, lines) in zip(selections, bases, strict=True):
        name = merge_rules.header_name(lines) or f"{kind}-{tag}"
        text = merge_rules.merge_lines(label, lines, extras, name)
        write_output(args.output_dir / f"{kind}-{tag}.rules", text)


def emit_all(args: argparse.Namespace, root: Path) -> None:
    if args.output is not None:
        fail("--all emits one file per artifact; use --output-dir")
    if args.extra:
        fail("--extra is for ad-hoc --select mode; use config/rules.toml overlays with --all")
    if args.name:
        fail("--name is only valid with --output")
    assert args.output_dir is not None

    for kind, tag, mode, source in plan_entries(root, args.config):
        destination = args.output_dir / f"{kind}-{tag}.rules"
        if mode == "authored":
            text = "\n".join(merge_rules.read_lines(Path(source))).rstrip() + "\n"
            write_output(destination, text)
            continue

        label = f"{kind}:{tag}"
        lines = generate_base(kind, tag, database_for(kind, args, root))
        name = merge_rules.header_name(lines) or f"{kind}-{tag}"
        overlays = []
        if mode == "overlay":
            overlays.append((f"overlay: {Path(source).name}", merge_rules.read_lines(Path(source))))
        write_output(destination, merge_rules.merge_lines(label, lines, overlays, name))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--select",
        action="append",
        metavar="KIND:TAG",
        help="read one category from a geo database (repeatable)",
    )
    source.add_argument(
        "--all",
        action="store_true",
        help="emit every artifact declared in config/*-tags.txt and config/rules.toml",
    )
    parser.add_argument("--geosite", type=Path, help="geosite.dat (default: <root>/.cache/geosite.dat)")
    parser.add_argument("--geoip", type=Path, help="geoip.dat (default: <root>/.cache/geoip.dat)")
    parser.add_argument(
        "--extra",
        action="append",
        default=[],
        type=Path,
        metavar="RULES",
        help="additional .rules file to append (repeatable; --select mode only)",
    )
    parser.add_argument("--name", help="name for a single merged output")
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("-o", "--output", type=Path, help="write one .rules file, or '-' for stdout")
    output.add_argument("--output-dir", type=Path, help="write one .rules file per artifact")
    parser.add_argument("--config", type=Path, help="source policy for --all (default: config/rules.toml)")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    args = parser.parse_args()

    root = args.root.resolve()
    if args.select:
        emit_selected(args, root, [parse_selection(value) for value in args.select])
    else:
        emit_all(args, root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
