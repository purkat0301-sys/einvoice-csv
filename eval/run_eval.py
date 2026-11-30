"""Check einvoice-csv against labels that someone else wrote.

  python eval/run_eval.py unit    --corpus DIR   per-case labels from the EN 16931 validation artefacts' own test suite
  python eval/run_eval.py samples --corpus DIR   official sample invoices that are meant to be valid: nothing may be flagged
  python eval/run_eval.py mutate  --corpus DIR   (own labels) move a total of a valid sample by 0.05: the matching rule must fire
  python eval/run_eval.py vat     --corpus DIR   per-case labels for BR-S, BR-Z and BR-E (VAT categories) from the same test suite

DIR is a checkout of https://github.com/ConnectingEurope/eInvoicing-EN16931 (EUPL-1.2), kept outside this repository.
The test files are NOT copied here. Every case carries <success>RULE</success> (the rule must hold) or
<error>RULE</error> (the rule must fire), written by the standard's maintainers, not by this project.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from einvoice_csv.checks import check  # noqa: E402
from einvoice_csv.reader import from_element  # noqa: E402
from einvoice_csv.xmlutil import ReadError, local, parse  # noqa: E402

GRADED = {f"BR-CO-{n}" for n in range(10, 18)} | {"PEPPOL-EN16931-R120"}
ALIAS = {"LINE-AMOUNT": "PEPPOL-EN16931-R120"}


def cases(path: Path):
    """Yield (case id, {rule: expected_fires}, invoice element) for a vefa testSet file."""
    root = parse(path.read_bytes())
    k = 0
    for t in root:
        if local(t) != "test":
            continue
        k += 1
        labels: dict[str, bool] = {}
        doc = None
        for c in t:
            if local(c) == "assert":
                for x in c:
                    if local(x) in ("success", "error"):
                        labels[(x.text or "").strip()] = local(x) == "error"
            elif local(c) in ("Invoice", "CreditNote", "CrossIndustryInvoice"):
                doc = c
        if doc is not None and labels:
            yield f"{path.name}#{t.get('id') or k}", labels, doc


def unit(corpus: Path, peppol: Path | None) -> int:
    files = sorted(p for d in ("Invoice-unit-UBL", "CreditNote-unit-UBL") for p in (corpus / "test" / d).glob("BR-CO-1[0-7]*.xml"))
    files += sorted((corpus / "test" / "cii").glob("BR-CO-1[0-7]*.xml"))
    if peppol:
        files += sorted((peppol / "rules" / "unit-UBL-PEPPOL").glob("PEPPOL-EN16931-R120.xml"))
        files += sorted((peppol / "rules" / "unit-CII-PEPPOL").glob("PEPPOL-EN16931-R120.xml"))
    tp, fp, fn, tn = Counter(), Counter(), Counter(), Counter()
    wrong: list[str] = []
    n = 0
    for f in files:
        for cid, labels, el in cases(f):
            try:
                inv = from_element(el)
            except ReadError as exc:
                wrong.append(f"{cid}: unreadable ({exc})")
                continue
            fired = {ALIAS.get(x.code, x.code) for x in check(inv)}
            for rule, expect in labels.items():
                if rule not in GRADED:
                    continue
                n += 1
                got = rule in fired
                if expect and got:
                    tp[rule] += 1
                elif expect and not got:
                    fn[rule] += 1
                    wrong.append(f"{cid}: {rule} should fire, did not")
                elif not expect and got:
                    fp[rule] += 1
                    wrong.append(f"{cid}: {rule} should hold, was flagged: " + "; ".join(x.message for x in check(inv) if ALIAS.get(x.code, x.code) == rule))
                else:
                    tn[rule] += 1
    print(f"{'rule':<22}{'must-fire':>10}{'caught':>8}{'missed':>8}{'must-hold':>10}{'held':>6}{'false':>7}")
    for r in sorted(GRADED):
        print(f"{r:<22}{tp[r] + fn[r]:>10}{tp[r]:>8}{fn[r]:>8}{tn[r] + fp[r]:>10}{tn[r]:>6}{fp[r]:>7}")
    print(f"labelled checks: {n}; correct: {sum(tp.values()) + sum(tn.values())}; wrong: {len(wrong)}")
    for w in wrong:
        print("  " + w)
    return 1 if wrong else 0


VAT_DIRS = {"dev": ["Invoice-unit-UBL"], "holdout": ["CreditNote-unit-UBL", "cii"]}


def vat(corpus: Path, split: str) -> int:
    """Grade BR-S-*, BR-Z-* and BR-E-* on the maintainers' unit cases.

    "dev" (UBL invoices) was used while writing the rules; "holdout" (UBL credit notes and CII) was run once after."""
    files = sorted(p for d in VAT_DIRS[split] for p in (corpus / "test" / d).glob("BR-[SZE]-*.xml"))
    per = Counter()
    ok_per = Counter()
    wrong: list[str] = []
    for f in files:
        for cid, labels, el in cases(f):
            try:
                inv = from_element(el)
            except ReadError as exc:
                wrong.append(f"{cid}: unreadable ({exc})")
                continue
            fired = {x.code for x in check(inv)}
            for rule, expect in labels.items():
                if not rule.startswith(("BR-S-", "BR-Z-", "BR-E-")):
                    continue
                family = rule[:4]
                per[family] += 1
                if (rule in fired) == expect:
                    ok_per[family] += 1
                else:
                    wrong.append(f"{cid}: {rule} {'should fire, did not' if expect else 'should hold, was flagged'}")
    print(f"split: {split} ({', '.join(VAT_DIRS[split])}); files: {len(files)}")
    for fam in sorted(per):
        print(f"{fam}-*  labelled checks {per[fam]:>4}  correct {ok_per[fam]:>4}")
    print(f"labelled checks: {sum(per.values())}; correct: {sum(ok_per.values())}; wrong: {len(wrong)}")
    for w in wrong:
        print("  " + w)
    return 1 if wrong else 0


def samples(corpus: Path, extra: list[Path]) -> int:
    """Base rules (BR-CO-*) are graded on every sample. The line rule is a Peppol rule, so it is graded only on
    the Peppol / XRechnung samples (--extra); on the plain EN 16931 examples it is listed but not graded."""
    groups = {"en16931 examples (base rules graded, line rule informational)": sorted(list((corpus / "ubl/examples").glob("*.[xX][mM][lL]")) + list((corpus / "cii/examples").glob("*.[xX][mM][lL]")))}
    for e in extra:
        groups[f"{e.parent.name}/{e.name} (all rules graded)"] = sorted(e.rglob("*.xml"))
    bad = 0
    for title, files in groups.items():
        graded_lines = not title.startswith("en16931")
        base, line, unread = Counter(), [], 0
        for f in files:
            try:
                inv = from_element(parse(f.read_bytes()))
            except ReadError:
                unread += 1
                continue
            for x in check(inv):
                if x.code == "LINE-AMOUNT":
                    line.append(f.name)
                else:
                    base[x.code] += 1
        n_line = len(set(line))
        print(f"{title}: files {len(files)}, unreadable {unread}, base-rule findings {sum(base.values())}, files with line-rule findings {n_line}")
        bad += sum(base.values()) + (n_line if graded_lines else 0) + unread
    return 1 if bad else 0


MUTATIONS = {  # (syntax root, element) -> rule that must fire when that amount is moved by 0.05
    ("ubl", "LineExtensionAmount", "LegalMonetaryTotal"): "BR-CO-10",
    ("ubl", "TaxExclusiveAmount", "LegalMonetaryTotal"): "BR-CO-13",
    ("ubl", "TaxInclusiveAmount", "LegalMonetaryTotal"): "BR-CO-15",
    ("ubl", "PayableAmount", "LegalMonetaryTotal"): "BR-CO-16",
    ("cii", "LineTotalAmount", "SpecifiedTradeSettlementHeaderMonetarySummation"): "BR-CO-10",
    ("cii", "TaxBasisTotalAmount", "SpecifiedTradeSettlementHeaderMonetarySummation"): "BR-CO-13",
    ("cii", "GrandTotalAmount", "SpecifiedTradeSettlementHeaderMonetarySummation"): "BR-CO-15",
    ("cii", "DuePayableAmount", "SpecifiedTradeSettlementHeaderMonetarySummation"): "BR-CO-16",
}


def mutate(corpus: Path, extra: list[Path]) -> int:
    """Sensitivity check with labels written by this project: move one total of a valid invoice by 0.05 and the
    matching rule must fire. Not independent; it only shows the checks are not blind."""
    from decimal import Decimal
    files = list((corpus / "ubl/examples").glob("*.[xX][mM][lL]")) + list((corpus / "cii/examples").glob("*.[xX][mM][lL]"))
    for e in extra:
        files += list(e.rglob("*.xml"))
    tried = caught = 0
    missed: list[str] = []
    for f in sorted(files):
        try:
            root = parse(f.read_bytes())
            inv0 = from_element(root)
        except ReadError:
            continue
        for (syn, name, parent), rule in MUTATIONS.items():
            if inv0.syntax != syn:
                continue
            root = parse(f.read_bytes())
            target = next((el for p in root.iter() if local(p) == parent for el in p if local(el) == name), None)
            if target is None or not (target.text or "").strip():
                continue
            target.text = str(Decimal(target.text.strip()) + Decimal("0.05"))
            tried += 1
            if rule in {x.code for x in check(from_element(root), exact=True)}:
                caught += 1
            else:
                missed.append(f"{f.name}: {name} + 0.05 did not fire {rule}")
    print(f"mutations: {tried}; caught: {caught}; missed: {len(missed)}")
    for m in missed:
        print("  " + m)
    return 1 if missed else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["unit", "samples", "mutate", "vat"])
    ap.add_argument("--split", choices=["dev", "holdout"], default="holdout", help="vat only")
    ap.add_argument("--corpus", required=True, type=Path)
    ap.add_argument("--peppol", type=Path, help="checkout of OpenPEPPOL/peppol-bis-invoice-3 (unit tests for the line amount rule)")
    ap.add_argument("--extra", type=Path, action="append", default=[], help="more folders of valid sample XML (samples only)")
    a = ap.parse_args()
    if a.what == "unit":
        return unit(a.corpus, a.peppol)
    if a.what == "vat":
        return vat(a.corpus, a.split)
    return samples(a.corpus, a.extra) if a.what == "samples" else mutate(a.corpus, a.extra)


if __name__ == "__main__":
    sys.exit(main())
