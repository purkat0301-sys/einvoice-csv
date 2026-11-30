"""EN 16931 arithmetic rules, written from the rule texts (BR-CO-10 to BR-CO-17) plus the line-amount rule.

A rule is only evaluated when the amounts it compares are present. Money is Decimal; equality is exact
unless a tolerance is given.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .model import Invoice
from .vat import RULES as VAT_RULES
from .vat import check_vat_categories

ZERO = Decimal(0)
CENT = Decimal("0.01")
LINE_SLACK = Decimal("0.02")

RULES = {
    "BR-CO-10": "Sum of invoice line net amounts (BT-106) must equal the sum of the line net amounts",
    "BR-CO-11": "Sum of document-level allowances (BT-107) must equal the sum of the allowance amounts",
    "BR-CO-12": "Sum of document-level charges (BT-108) must equal the sum of the charge amounts",
    "BR-CO-13": "Total without VAT (BT-109) must equal lines - allowances + charges",
    "BR-CO-14": "Total VAT amount (BT-110) must equal the sum of the VAT category amounts",
    "BR-CO-15": "Total with VAT (BT-112) must equal total without VAT + total VAT",
    "BR-CO-16": "Amount due (BT-115) must equal total with VAT - prepaid + rounding",
    "BR-CO-17": "VAT category amount (BT-117) must equal taxable amount x rate / 100, rounded to cents",
    "LINE-AMOUNT": "(Peppol R120) Line net amount (BT-131) must equal quantity x price / base quantity - allowances + charges, rounded to cents",
}
RULES.update(VAT_RULES)


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    where: str = ""


def q2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def check(inv: Invoice, tolerance: Decimal = ZERO, exact: bool = False, line_amounts: bool = True,
          vat_categories: bool = True) -> list[Finding]:
    """Run the rules.

    ``tolerance`` is an absolute allowance for every comparison. BR-CO-17 additionally follows the way the
    published EN 16931 validators treat VAT rounding: a VAT amount within one currency unit of the computed one is
    accepted (strictly less than 1 for UBL, up to and including 1 for CII). Pass ``exact=True`` to require
    the cent-exact value instead. The line amount rule is likewise accepted within 0.02 (the Peppol allowance for
    price rounding) unless ``exact`` is set.
    """
    out: list[Finding] = []
    t = inv.totals

    def differ(a: Decimal, b: Decimal) -> bool:
        return abs(a - b) > tolerance

    def report(code: str, a: Decimal, b: Decimal, where: str = "") -> None:
        out.append(Finding(code, f"{RULES[code]}: declared {a}, recomputed {b}", where))

    # BR-CO-10
    line_nets = [ln.net for ln in inv.lines if ln.net is not None]
    if t.lines is not None and inv.lines and len(line_nets) == len(inv.lines):
        s = sum(line_nets, ZERO)
        if differ(t.lines, s):
            report("BR-CO-10", t.lines, s)
    # BR-CO-11 / 12
    for code, flag, declared in (("BR-CO-11", False, t.allowances), ("BR-CO-12", True, t.charges)):
        amounts = [c.amount for c in inv.doc_charges if c.is_charge == flag]
        if declared is not None and all(a is not None for a in amounts) and (amounts or declared):
            s = sum(amounts, ZERO)
            if differ(declared, s):
                report(code, declared, s)
    # BR-CO-13
    if t.tax_exclusive is not None and t.lines is not None:
        e = t.lines - (t.allowances or ZERO) + (t.charges or ZERO)
        if differ(t.tax_exclusive, e):
            report("BR-CO-13", t.tax_exclusive, e)
    # BR-CO-14
    taxes = [v.tax for v in inv.vat]
    if t.tax is not None and inv.vat and all(x is not None for x in taxes):
        s = sum(taxes, ZERO)
        if differ(t.tax, s):
            report("BR-CO-14", t.tax, s)
    # BR-CO-15: exactly one VAT total in the document currency, and gross = net + VAT
    if inv.currency and inv.tax_totals:
        same = [a for a, c in inv.tax_totals if c in ("", inv.currency)]
        if len(same) != 1:
            out.append(Finding("BR-CO-15", f"{RULES['BR-CO-15']}: found {len(same)} VAT totals in {inv.currency}, expected exactly one"))
    if t.tax_inclusive is not None and t.tax_exclusive is not None:
        e = t.tax_exclusive + (t.tax or ZERO)
        if differ(t.tax_inclusive, e) and not any(f.code == "BR-CO-15" for f in out):
            report("BR-CO-15", t.tax_inclusive, e)
    # BR-CO-16
    if t.payable is not None and t.tax_inclusive is not None:
        e = t.tax_inclusive - (t.prepaid or ZERO) + (t.rounding or ZERO)
        if differ(t.payable, e):
            report("BR-CO-16", t.payable, e)
    # BR-CO-17
    for i, v in enumerate(inv.vat, 1):
        if v.tax is None or v.taxable is None:
            continue
        if exact:
            if v.percent is None:
                continue
            e = q2(v.taxable * v.percent / 100)
            bad = differ(v.tax, e)
        elif v.percent is None or abs(v.percent) < Decimal("0.5"):
            # a rate that is missing or rounds to zero: the amount has to round to zero as well
            e = ZERO
            bad = abs(v.tax) >= Decimal("0.5")
        else:
            e = q2(abs(v.taxable) * abs(v.percent) / 100)
            gap = abs(abs(v.tax) - e)
            bad = gap >= 1 if inv.syntax == "ubl" else gap > 1
        if bad:
            report("BR-CO-17", v.tax, e, f"vat[{i}]")
    # line amount: quantity x price / base quantity, with the line's own allowances and charges
    for ln in inv.lines if line_amounts else []:
        if ln.price is not None and (ln.net is None or ln.quantity is None):
            out.append(Finding("LINE-AMOUNT", f"{RULES['LINE-AMOUNT']}: the line has a price but no {'quantity' if ln.quantity is None else 'net amount'}", f"line {ln.id}"))
            continue
        if ln.net is None or ln.quantity is None or ln.price is None:
            continue
        base = ln.base_quantity if ln.base_quantity not in (None, ZERO) else Decimal(1)
        adj = ZERO
        ok = True
        for c in ln.charges:
            if c.amount is None:
                ok = False
                break
            adj += c.amount if c.is_charge else -c.amount
        if not ok:
            continue
        e = q2(ln.quantity * (ln.price / base) + adj)
        gap = abs(ln.net - e)
        if gap > (tolerance if exact else max(tolerance, LINE_SLACK)):
            report("LINE-AMOUNT", ln.net, e, f"line {ln.id}")
    if vat_categories:
        out += [Finding(code, msg, where) for code, msg, where in check_vat_categories(inv, tolerance, exact)]
    return out
