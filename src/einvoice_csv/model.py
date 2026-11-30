"""Format-neutral invoice model. Every value is optional so that partial documents can be read."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Charge:
    is_charge: bool
    amount: Decimal | None
    base: Decimal | None = None
    percent: Decimal | None = None
    reason: str = ""
    vat_category: str = ""                 # BT-95 / BT-102
    vat_percent: Decimal | None = None     # BT-96 / BT-103


@dataclass
class VatBreakdown:
    category: str = ""
    percent: Decimal | None = None
    taxable: Decimal | None = None
    tax: Decimal | None = None
    exemption_reason: str = ""       # BT-120
    exemption_code: str = ""         # BT-121


@dataclass
class Line:
    id: str = ""
    name: str = ""
    quantity: Decimal | None = None
    unit: str = ""
    price: Decimal | None = None
    base_quantity: Decimal | None = None
    net: Decimal | None = None
    vat_category: str = ""
    vat_percent: Decimal | None = None
    charges: list[Charge] = field(default_factory=list)


@dataclass
class Totals:
    lines: Decimal | None = None          # BT-106
    allowances: Decimal | None = None     # BT-107
    charges: Decimal | None = None        # BT-108
    tax_exclusive: Decimal | None = None  # BT-109
    tax: Decimal | None = None            # BT-110
    tax_inclusive: Decimal | None = None  # BT-112
    prepaid: Decimal | None = None        # BT-113
    rounding: Decimal | None = None       # BT-114
    payable: Decimal | None = None        # BT-115


@dataclass
class Invoice:
    syntax: str = ""            # "ubl" or "cii"
    id: str = ""
    kind: str = ""              # Invoice, CreditNote
    type_code: str = ""
    issue_date: str = ""
    due_date: str = ""
    currency: str = ""
    seller: str = ""
    seller_vat: str = ""
    seller_tax_registration: str = ""   # BT-32
    seller_tax_representative_vat: str = ""  # BT-63
    buyer: str = ""
    buyer_vat: str = ""
    buyer_reference: str = ""
    iban: str = ""
    payment_terms: str = ""
    totals: Totals = field(default_factory=Totals)
    doc_charges: list[Charge] = field(default_factory=list)
    vat: list[VatBreakdown] = field(default_factory=list)
    vat_categories_all: list[str] = field(default_factory=list)  # BT-118 of every VAT breakdown, in every UBL TaxTotal
    tax_totals: list[tuple[Decimal | None, str]] = field(default_factory=list)  # every BT-110 style total with its currency
    lines: list[Line] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # values that could not be read
