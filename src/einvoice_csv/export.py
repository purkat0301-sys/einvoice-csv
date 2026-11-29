"""CSV output. Amounts are written as plain decimals exactly as found in the XML."""

from __future__ import annotations

import csv
from decimal import Decimal
from typing import Iterable, TextIO

from .model import Invoice

HEADER_COLUMNS = [
    "file", "syntax", "invoice_id", "kind", "type_code", "issue_date", "due_date", "currency",
    "seller", "seller_vat", "buyer", "buyer_vat", "buyer_reference", "iban", "payment_terms",
    "lines_net", "allowances", "charges", "net_total", "vat_total", "gross_total", "prepaid", "rounding", "payable",
    "line_count",
]
LINE_COLUMNS = ["file", "invoice_id", "line_id", "name", "quantity", "unit", "price", "base_quantity", "net", "vat_category", "vat_percent"]
VAT_COLUMNS = ["file", "invoice_id", "category", "percent", "taxable", "vat"]


def _s(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, Decimal):
        return format(v, "f")
    return str(v)


def _safe(v: str) -> str:
    """Neutralise spreadsheet formula injection for text taken from the document."""
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def header_row(name: str, i: Invoice) -> list[str]:
    t = i.totals
    text = [i.id, i.kind, i.type_code, i.issue_date, i.due_date, i.currency, i.seller, i.seller_vat, i.buyer, i.buyer_vat, i.buyer_reference, i.iban, i.payment_terms]
    nums = [t.lines, t.allowances, t.charges, t.tax_exclusive, t.tax, t.tax_inclusive, t.prepaid, t.rounding, t.payable]
    return [_safe(name), i.syntax] + [_safe(x) for x in text] + [_s(x) for x in nums] + [str(len(i.lines))]


def write(invoices: Iterable[tuple[str, Invoice]], headers: TextIO, lines: TextIO, vat: TextIO | None = None) -> int:
    hw = csv.writer(headers, lineterminator="\n")
    lw = csv.writer(lines, lineterminator="\n")
    vw = csv.writer(vat, lineterminator="\n") if vat else None
    hw.writerow(HEADER_COLUMNS)
    lw.writerow(LINE_COLUMNS)
    if vw:
        vw.writerow(VAT_COLUMNS)
    n = 0
    for name, i in invoices:
        n += 1
        hw.writerow(header_row(name, i))
        for ln in i.lines:
            lw.writerow([_safe(name), _safe(i.id), _safe(ln.id), _safe(ln.name), _s(ln.quantity), ln.unit, _s(ln.price), _s(ln.base_quantity), _s(ln.net), ln.vat_category, _s(ln.vat_percent)])
        if vw:
            for v in i.vat:
                vw.writerow([_safe(name), _safe(i.id), v.category, _s(v.percent), _s(v.taxable), _s(v.tax)])
    return n
