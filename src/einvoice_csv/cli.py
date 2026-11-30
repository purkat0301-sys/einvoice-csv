"""Command line: ``einvoice-csv convert`` and ``einvoice-csv check``."""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import __version__
from .checks import RULES, check
from .export import write
from .reader import from_path
from .xmlutil import ReadError


def _expand(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for s in paths:
        p = Path(s)
        if p.is_dir():
            out += sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() == ".xml")
        else:
            out.append(p)
    return out


def _load(files: list[Path]):
    ok, bad = [], 0
    for f in files:
        try:
            ok.append((f.name, from_path(f)))
        except (ReadError, OSError) as exc:
            bad += 1
            print(f"{f}: {exc}", file=sys.stderr)
    return ok, bad


def _tol(s: str) -> Decimal:
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"{s!r} is not a number") from None
    if not d.is_finite() or d < 0:
        raise argparse.ArgumentTypeError("tolerance must be a non-negative number")
    return d


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="einvoice-csv", description="Read UBL / CII e-invoices into CSV and re-check their totals (EN 16931 BR-CO-10..17) and VAT categories (BR-S, BR-Z, BR-E).")
    ap.add_argument("--version", action="version", version=f"einvoice-csv {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("convert", help="write headers.csv, lines.csv and vat.csv")
    c.add_argument("inputs", nargs="+", help="XML files or folders")
    c.add_argument("-o", "--out-dir", default=".", help="folder for the CSV files (default: current folder)")
    k = sub.add_parser("check", help="re-compute the totals and report rule violations")
    k.add_argument("inputs", nargs="+")
    k.add_argument("--tolerance", type=_tol, default=Decimal(0), help="allowed absolute difference (default 0)")
    k.add_argument("--exact", action="store_true", help="cent-exact VAT and line amounts instead of the validators' allowance (VAT within 1.00, lines within 0.02)")
    k.add_argument("--skip-lines", action="store_true", help="skip the per-line amount check (Peppol R120, not part of the base EN 16931 rules)")
    k.add_argument("--skip-vat-categories", action="store_true", help="skip the BR-S, BR-Z and BR-E VAT category rules")
    k.add_argument("--rules", action="store_true", help="print the rules and exit")
    args = ap.parse_args(argv)

    if args.cmd == "check" and args.rules:
        for code, text in RULES.items():
            print(f"{code}: {text}")
        return 0
    files = _expand(args.inputs)
    if not files:
        print("no XML files found", file=sys.stderr)
        return 2
    loaded, bad = _load(files)
    if args.cmd == "convert":
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        with (out / "headers.csv").open("w", newline="", encoding="utf-8") as h, (out / "lines.csv").open("w", newline="", encoding="utf-8") as ln, (out / "vat.csv").open("w", newline="", encoding="utf-8") as v:
            n = write(loaded, h, ln, v)
        print(f"{n} invoice(s) written to {out}", file=sys.stderr)
        return 2 if bad else 0
    flagged = 0
    for name, inv in loaded:
        findings = check(inv, args.tolerance, exact=args.exact, line_amounts=not args.skip_lines,
                         vat_categories=not args.skip_vat_categories)
        for p in inv.problems:
            print(f"{name}: warning: {p}")
        if findings:
            flagged += 1
        for f in findings:
            print(f"{name}: {f.code}{' ' + f.where if f.where else ''}: {f.message}")
    print(f"{len(loaded)} checked, {flagged} with findings, {bad} unreadable", file=sys.stderr)
    return 2 if bad else (1 if flagged else 0)


if __name__ == "__main__":
    sys.exit(main())
