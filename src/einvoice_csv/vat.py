"""EN 16931 VAT category rules for Standard rated (S), Zero rated (Z) and Exempt from VAT (E).

Written from the rule texts BR-S-01..10, BR-Z-01..10 and BR-E-01..10. The ten rules have the same shape for
each category:

  01  a line, allowance or charge of the category needs a VAT breakdown of it (S: at least one, Z/E: exactly one)
  02  a line of the category needs a seller VAT id, tax registration id or tax representative VAT id
  03  the same for a document level allowance, 04 for a document level charge
  05  the line VAT rate: S greater than zero, Z/E zero;  06 the allowance rate, 07 the charge rate
  08  the breakdown taxable amount equals lines + charges - allowances of the category (S: per rate)
  09  the breakdown VAT amount: S taxable x rate, Z/E zero
  10  exemption reason or code: S/Z must not have one, E must have one
"""

from __future__ import annotations

from decimal import Decimal

from .model import Invoice

ZERO = Decimal(0)
NAMES = {"S": "Standard rated", "Z": "Zero rated", "E": "Exempt from VAT"}

_TEXT = {
    "01": "{name} lines, allowances or charges need {many} VAT breakdown with category {c}",
    "02": "an invoice line with category {c} needs the seller VAT id (BT-31), tax registration id (BT-32) or tax representative VAT id (BT-63)",
    "03": "a document level allowance with category {c} needs the seller VAT id (BT-31), tax registration id (BT-32) or tax representative VAT id (BT-63)",
    "04": "a document level charge with category {c} needs the seller VAT id (BT-31), tax registration id (BT-32) or tax representative VAT id (BT-63)",
    "05": "an invoice line with category {c} must have a VAT rate (BT-152) {rate}",
    "06": "a document level allowance with category {c} must have a VAT rate (BT-96) {rate}",
    "07": "a document level charge with category {c} must have a VAT rate (BT-103) {rate}",
    "08": "the {c} taxable amount (BT-116) must equal the {c} line net amounts + charges - allowances{per}",
    "09": "the {c} VAT amount (BT-117) must equal {what}",
    "10": "a VAT breakdown with category {c} {must} a VAT exemption reason (BT-120) or reason code (BT-121)",
}

RULES = {}
for _c, _name in NAMES.items():
    for _n, _t in _TEXT.items():
        RULES[f"BR-{_c}-{_n}"] = f"({_name}) " + _t.format(
            c=_c, name=_name, many="at least one" if _c == "S" else "exactly one",
            rate="greater than zero" if _c == "S" else "of zero", per=" with the same rate" if _c == "S" else "",
            what="taxable amount x rate / 100" if _c == "S" else "zero", must="must have" if _c == "E" else "must not have")


def _q2(x: Decimal) -> Decimal:
    from .checks import q2
    return q2(x)


def check_vat_categories(inv: Invoice, tolerance: Decimal = ZERO, exact: bool = False) -> list[tuple[str, str, str]]:
    """Return (code, message, where) for every violated BR-S / BR-Z / BR-E rule."""
    out: list[tuple[str, str, str]] = []

    def report(code: str, detail: str = "", where: str = "") -> None:
        out.append((code, RULES[code] + (f": {detail}" if detail else ""), where))

    allowances = [c for c in inv.doc_charges if not c.is_charge]
    charges = [c for c in inv.doc_charges if c.is_charge]
    has_seller_id = bool(inv.seller_vat or inv.seller_tax_registration or inv.seller_tax_representative_vat)

    for cat in NAMES:
        lines = [ln for ln in inv.lines if ln.vat_category == cat]
        allw = [c for c in allowances if c.vat_category == cat]
        chrg = [c for c in charges if c.vat_category == cat]
        rows = [v for v in inv.vat if v.category == cat]

        # 01
        if lines or allw or chrg:
            # count breakdowns everywhere they occur (a UBL file may carry more than one TaxTotal)
            found = inv.vat_categories_all.count(cat) if inv.vat_categories_all else len(rows)
            if (cat == "S" and not found) or (cat != "S" and found != 1):
                report(f"BR-{cat}-01", f"found {found}")
        # 02 - 04
        if not has_seller_id:
            for n, items in (("02", lines), ("03", allw), ("04", chrg)):
                if items:
                    report(f"BR-{cat}-{n}")

        # 05 - 07
        def rate_ok(r: Decimal | None) -> bool:
            if r is None:
                return False
            return r > 0 if cat == "S" else r == 0

        for ln in lines:
            if not rate_ok(ln.vat_percent):
                report(f"BR-{cat}-05", f"rate is {ln.vat_percent if ln.vat_percent is not None else 'missing'}", f"line {ln.id}")
        for n, items in (("06", allw), ("07", chrg)):
            for i, c in enumerate(items, 1):
                if not rate_ok(c.vat_percent):
                    report(f"BR-{cat}-{n}", f"rate is {c.vat_percent if c.vat_percent is not None else 'missing'}",
                           f"{'allowance' if n == '06' else 'charge'} {i}")

        # 08
        def basis(rate: Decimal | None) -> Decimal | None:
            def pick(items):
                return [x for x in items if cat != "S" or (x.vat_percent is not None and rate is not None and x.vat_percent == rate)]
            ls, al, ch = pick(lines), pick(allw), pick(chrg)
            if any(x.net is None for x in ls) or any(x.amount is None for x in al + ch):
                return None
            return sum((x.net for x in ls), ZERO) + sum((x.amount for x in ch), ZERO) - sum((x.amount for x in al), ZERO)

        for i, v in enumerate(rows, 1):
            if v.taxable is None:
                continue
            e = basis(v.percent)
            if e is not None and abs(v.taxable - e) > tolerance:
                report(f"BR-{cat}-08", f"declared {v.taxable}, recomputed {e}", f"vat[{inv.vat.index(v) + 1}]")

        # 09
        for v in rows:
            where = f"vat[{inv.vat.index(v) + 1}]"
            if v.tax is None:
                continue
            if cat != "S":
                if abs(v.tax) > tolerance:
                    report(f"BR-{cat}-09", f"declared {v.tax}", where)
                continue
            if v.taxable is None or v.percent is None:
                continue
            e = _q2(v.taxable * v.percent / 100)
            # like BR-CO-17: the published validators accept a VAT amount within one currency unit unless exact
            limit = tolerance if exact else max(tolerance, Decimal("0.99") if inv.syntax == "ubl" else Decimal(1))
            if abs(v.tax - e) > limit:
                report("BR-S-09", f"declared {v.tax}, recomputed {e}", where)

        # 10
        for v in rows:
            has = bool(v.exemption_reason or v.exemption_code)
            if (cat == "E") != has:
                report(f"BR-{cat}-10", "", f"vat[{inv.vat.index(v) + 1}]")
    return out
