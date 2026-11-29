from decimal import Decimal

import pytest
from conftest import CII, ubl

from einvoice_csv.reader import from_bytes
from einvoice_csv.xmlutil import ReadError


def test_ubl_header_fields():
    inv = from_bytes(ubl())
    assert (inv.syntax, inv.kind, inv.id, inv.type_code, inv.currency) == ("ubl", "Invoice", "INV-1", "380", "EUR")
    assert inv.seller == "Seller GmbH" and inv.seller_vat == "DE123"
    assert inv.buyer == 'Buyer, "Ltd"'
    assert inv.issue_date == "2026-11-01" and inv.buyer_reference == "PO-7"


def test_ubl_totals_and_vat():
    inv = from_bytes(ubl())
    assert inv.totals.lines == Decimal("20") and inv.totals.payable == Decimal("25") and inv.totals.tax == Decimal("5")
    assert inv.vat[0].percent == Decimal("25") and inv.vat[0].taxable == Decimal("20")


def test_ubl_line_quantity_without_children_is_read():
    # regression: an Element without children is falsy, a `kid(a) or kid(b)` lookup lost the quantity
    inv = from_bytes(ubl())
    assert inv.lines[0].quantity == Decimal("2") and inv.lines[0].unit == "C62" and inv.lines[0].price == Decimal("10")


def test_creditnote_quantity():
    xml = ubl(root="CreditNote").replace(b"InvoicedQuantity", b"CreditedQuantity").replace(b"InvoiceLine", b"CreditNoteLine")
    inv = from_bytes(xml)
    assert inv.kind == "CreditNote" and inv.lines[0].quantity == Decimal("2")


def test_cii_fields():
    inv = from_bytes(CII)
    assert inv.syntax == "cii" and inv.id == "CII-9" and inv.issue_date == "2026-11-05" and inv.due_date == "2026-12-05"
    assert inv.seller == "Seller SA" and inv.seller_vat == "FR99"
    assert inv.totals.tax_inclusive == Decimal("35.70") and inv.totals.tax == Decimal("5.70")
    assert inv.lines[0].quantity == Decimal("3") and inv.lines[0].net == Decimal("30.00")


def test_unsupported_root():
    with pytest.raises(ReadError, match="unsupported root"):
        from_bytes(b"<Order/>")


def test_malformed():
    with pytest.raises(ReadError, match="well-formed"):
        from_bytes(b"<Invoice>")


@pytest.mark.parametrize("payload", [
    b'<?xml version="1.0"?><!DOCTYPE Invoice [<!ENTITY x "boom">]><Invoice>&x;</Invoice>',
    b'<!DOCTYPE Invoice SYSTEM "http://example.com/x.dtd"><Invoice/>',
])
def test_doctype_refused(payload):
    with pytest.raises(ReadError, match="DOCTYPE"):
        from_bytes(payload)


def test_bad_number_is_a_warning_not_a_crash():
    inv = from_bytes(ubl(net="abc"))
    assert inv.totals.lines is None
    assert any("not a number" in p for p in inv.problems)


def test_nan_and_infinity_are_not_numbers():
    inv = from_bytes(ubl(net="NaN", gross="Infinity"))
    assert inv.totals.lines is None and inv.totals.tax_inclusive is None
