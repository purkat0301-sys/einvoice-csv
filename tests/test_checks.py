from decimal import Decimal

from conftest import CII, ubl

from einvoice_csv.checks import check
from einvoice_csv.reader import from_bytes

AL = '<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:Amount currencyID="EUR">{}</cbc:Amount></cac:AllowanceCharge>'
CH = '<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:Amount currencyID="EUR">{}</cbc:Amount></cac:AllowanceCharge>'


def codes(xml, **kw):
    return sorted({f.code for f in check(from_bytes(xml), **kw)})


def test_clean_ubl():
    assert codes(ubl()) == []


def test_clean_cii():
    assert codes(CII) == []


def test_br_co_10_line_sum():
    two = (("1", "2", "10", "20"), ("2", "1", "5", "5"))
    assert codes(ubl(lines=two, net="25", vat="6.25", gross="31.25", payable="31.25")) == []
    # BT-106 says 20 but the lines add up to 25 (the cascade into BR-CO-13/15 is not what is asserted here)
    assert "BR-CO-10" in codes(ubl(lines=two, net="20"))


def test_br_co_13_total_without_vat():
    xml = ubl(net="20").replace(b'<cbc:TaxExclusiveAmount currencyID="EUR">20', b'<cbc:TaxExclusiveAmount currencyID="EUR">21')
    assert "BR-CO-13" in codes(xml)


def test_br_co_15_total_with_vat():
    assert codes(ubl(gross="26", payable="26")) == ["BR-CO-15"]


def test_br_co_16_payable():
    assert codes(ubl(payable="24")) == ["BR-CO-16"]


def test_br_co_16_prepaid_and_rounding():
    xml = ubl(payable="20").replace(b"</cac:LegalMonetaryTotal>", b'<cbc:PrepaidAmount currencyID="EUR">5</cbc:PrepaidAmount></cac:LegalMonetaryTotal>')
    assert codes(xml) == []
    xml = ubl(payable="20.10").replace(b"</cac:LegalMonetaryTotal>", b'<cbc:PrepaidAmount currencyID="EUR">5</cbc:PrepaidAmount><cbc:PayableRoundingAmount currencyID="EUR">0.10</cbc:PayableRoundingAmount></cac:LegalMonetaryTotal>')
    assert codes(xml) == []
    assert codes(xml.replace(b"20.10</cbc:PayableAmount>", b"20.20</cbc:PayableAmount>")) == ["BR-CO-16"]


def test_br_co_11_document_allowance():
    base = ubl(allowance=AL.format("2"), net="18", vat="4.50", gross="22.50", payable="22.50")
    ok = base.replace(b"<cbc:TaxExclusiveAmount", b'<cbc:AllowanceTotalAmount currencyID="EUR">2</cbc:AllowanceTotalAmount><cbc:TaxExclusiveAmount')
    assert "BR-CO-11" not in codes(ok)
    wrong = base.replace(b"<cbc:TaxExclusiveAmount", b'<cbc:AllowanceTotalAmount currencyID="EUR">3</cbc:AllowanceTotalAmount><cbc:TaxExclusiveAmount')
    assert "BR-CO-11" in codes(wrong)


def test_br_co_12_charge_total():
    xml = ubl(charge=CH.format("4"), net="24", vat="6", gross="30", payable="30").replace(b"<cbc:TaxExclusiveAmount", b'<cbc:ChargeTotalAmount currencyID="EUR">5</cbc:ChargeTotalAmount><cbc:TaxExclusiveAmount')
    assert "BR-CO-12" in codes(xml)


def test_br_co_14_vat_sum():
    xml = ubl().replace(b'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">5<', b'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">6<')
    assert "BR-CO-14" in codes(xml)


def test_br_co_17_official_tolerance_and_exact():
    # 20 x 25% = 5.00; a VAT amount of 5.40 is within one currency unit, so the validators accept it
    xml = ubl(vat="5.40", gross="25.40", payable="25.40")
    assert codes(xml) == []
    assert "BR-CO-17" in codes(xml, exact=True)
    # exactly 1.00 away is refused for UBL
    xml = ubl(vat="6.00", gross="26.00", payable="26.00")
    assert codes(xml) == ["BR-CO-17", "BR-S-09"]  # BR-S-09 is the same check for category S


def test_br_co_17_cii_allows_exactly_one():
    xml = CII.replace(b"5.70", b"6.70").replace(b"35.70", b"36.70")
    assert codes(xml) == []
    assert "BR-CO-17" in codes(xml, exact=True)


def test_br_co_17_zero_rate_needs_zero_vat():
    # category S with a 0 rate also breaks BR-S-05, so the VAT category rules are switched off here
    assert codes(ubl(pct="0", vat="0", gross="20", payable="20"), vat_categories=False) == []
    assert "BR-CO-17" in codes(ubl(pct="0", vat="3", gross="23", payable="23"), vat_categories=False)


def test_br_co_17_negative_rounds_half_up_away_from_zero():
    xml = ubl(lines=(("1", "-1", "72.50", "-72.50"),), net="-72.50", pct="19", vat="-13.78", gross="-86.28", payable="-86.28")
    assert codes(xml, exact=True) == []
    assert "BR-CO-17" in codes(ubl(lines=(("1", "-1", "72.50", "-72.50"),), net="-72.50", pct="19", vat="-13.77", gross="-86.27", payable="-86.27"), exact=True)


def test_tolerance_applies_to_totals():
    xml = ubl(payable="24.99")
    assert codes(xml) == ["BR-CO-16"]
    assert codes(xml, tolerance=Decimal("0.01")) == []


def test_two_vat_totals_in_document_currency():
    extra = '<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">1</cbc:TaxAmount></cac:TaxTotal>'
    xml = ubl(extra=extra)
    assert "BR-CO-15" in codes(xml)


def test_vat_total_only_in_foreign_currency():
    xml = ubl().replace(b'<cbc:TaxAmount currencyID="EUR">5</cbc:TaxAmount><cac:TaxSubtotal>', b'<cbc:TaxAmount currencyID="SEK">5</cbc:TaxAmount><cac:TaxSubtotal>')
    assert "BR-CO-15" in codes(xml)


def test_line_amount():
    assert codes(ubl(lines=(("1", "2", "10", "20.02"),), net="20.02", vat="5.01", gross="25.03", payable="25.03")) == []
    assert codes(ubl(lines=(("1", "2", "10", "20.03"),), net="20.03", vat="5.01", gross="25.04", payable="25.04")) == ["LINE-AMOUNT"]
    assert codes(ubl(lines=(("1", "2", "10", "20.01"),), net="20.01", vat="5", gross="25.01", payable="25.01"), exact=True) == ["LINE-AMOUNT"]


def test_line_amount_skipped_on_request():
    assert codes(ubl(lines=(("1", "2", "10", "99"),), net="99", vat="24.75", gross="123.75", payable="123.75"), line_amounts=False) == []


def test_line_with_base_quantity_and_line_allowance():
    xml = ubl(lines=(("1", "10", "20", "90"),), net="90", vat="22.50", gross="112.50", payable="112.50")
    xml = xml.replace(b"<cac:Price>", b'<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:Amount currencyID="EUR">30</cbc:Amount></cac:AllowanceCharge>'
                      b'<cac:AllowanceCharge><cbc:ChargeIndicator>true</cbc:ChargeIndicator><cbc:Amount currencyID="EUR">20</cbc:Amount></cac:AllowanceCharge><cac:Price>')
    xml = xml.replace(b'<cbc:PriceAmount currencyID="EUR">20</cbc:PriceAmount>', b'<cbc:PriceAmount currencyID="EUR">20</cbc:PriceAmount><cbc:BaseQuantity>2</cbc:BaseQuantity>')
    assert codes(xml) == []  # 10 x 20 / 2 - 30 + 20 = 90


def test_missing_amounts_are_not_guessed():
    xml = b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>'
    assert codes(xml) == []
