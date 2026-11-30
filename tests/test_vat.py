from conftest import CII, ubl

from einvoice_csv.checks import RULES, check
from einvoice_csv.reader import from_bytes

SELLER_VAT = b'<cac:PartyTaxScheme><cbc:CompanyID>DE123</cbc:CompanyID><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:PartyTaxScheme>'


def vat_codes(xml, **kw):
    return sorted({f.code for f in check(from_bytes(xml), **kw) if f.code[:4] in ("BR-S", "BR-Z", "BR-E")})


def as_cat(xml: bytes, cat: str, pct: str = "0", reason: str = "") -> bytes:
    """Turn the fixture's single S category (line and breakdown) into `cat` with rate `pct`."""
    xml = xml.replace(b"<cbc:ID>S</cbc:ID><cbc:Percent>25</cbc:Percent>", f"<cbc:ID>{cat}</cbc:ID><cbc:Percent>{pct}</cbc:Percent>".encode())
    if reason:
        xml = xml.replace(f"<cbc:Percent>{pct}</cbc:Percent></cac:TaxCategory></cac:TaxSubtotal>".encode(),
                          f"<cbc:Percent>{pct}</cbc:Percent>{reason}</cac:TaxCategory></cac:TaxSubtotal>".encode())
    return xml


def test_clean_standard_rated_invoice():
    assert vat_codes(ubl()) == []
    assert vat_codes(CII) == []


def test_standard_rate_must_be_positive_and_breakdown_present():
    assert vat_codes(ubl(pct="0", vat="0", gross="20", payable="20")) == ["BR-S-05"]
    no_breakdown = ubl().replace(b"<cbc:ID>S</cbc:ID><cbc:Percent>25</cbc:Percent></cac:TaxCategory></cac:TaxSubtotal>",
                                 b"<cbc:ID>AE</cbc:ID><cbc:Percent>0</cbc:Percent></cac:TaxCategory></cac:TaxSubtotal>")
    assert "BR-S-01" in vat_codes(no_breakdown)


def test_seller_identifier_needed():
    assert vat_codes(ubl().replace(SELLER_VAT, b"")) == ["BR-S-02"]
    tax_reg = b'<cac:PartyTaxScheme><cbc:CompanyID>201/113/40209</cbc:CompanyID><cac:TaxScheme><cbc:ID>FC</cbc:ID></cac:TaxScheme></cac:PartyTaxScheme>'
    assert vat_codes(ubl().replace(SELLER_VAT, tax_reg)) == []


def test_taxable_amount_per_rate():
    assert "BR-S-08" in vat_codes(ubl(taxable="19"))
    two = ubl(lines=(("1", "1", "10", "10"), ("2", "1", "10", "10")), net="20")
    assert vat_codes(two) == []


def test_standard_vat_amount_and_exemption_reason():
    assert vat_codes(ubl(vat="7", gross="27", payable="27")) == ["BR-S-09"]
    assert vat_codes(ubl(vat="5.40", gross="25.40", payable="25.40")) == []
    assert vat_codes(ubl(vat="5.40", gross="25.40", payable="25.40"), exact=True) == ["BR-S-09"]
    reason = ubl().replace(b"<cbc:Percent>25</cbc:Percent></cac:TaxCategory></cac:TaxSubtotal>",
                           b"<cbc:Percent>25</cbc:Percent><cbc:TaxExemptionReason>none</cbc:TaxExemptionReason></cac:TaxCategory></cac:TaxSubtotal>")
    assert vat_codes(reason) == ["BR-S-10"]


def test_zero_rated():
    z = as_cat(ubl(vat="0", gross="20", payable="20"), "Z")
    assert vat_codes(z) == []
    assert vat_codes(as_cat(ubl(vat="0", gross="20", payable="20"), "Z", pct="5")) == ["BR-Z-05"]
    assert "BR-Z-09" in vat_codes(as_cat(ubl(vat="1", gross="21", payable="21"), "Z"))
    assert "BR-Z-10" in vat_codes(as_cat(ubl(vat="0", gross="20", payable="20"), "Z", reason="<cbc:TaxExemptionReasonCode>VATEX-EU-O</cbc:TaxExemptionReasonCode>"))


def test_exempt_needs_reason_and_zero_vat():
    e = ubl(vat="0", gross="20", payable="20")
    assert vat_codes(as_cat(e, "E")) == ["BR-E-10"]
    assert vat_codes(as_cat(e, "E", reason="<cbc:TaxExemptionReason>Article 132</cbc:TaxExemptionReason>")) == []
    assert "BR-E-09" in vat_codes(as_cat(ubl(vat="2", gross="22", payable="22"), "E", reason="<cbc:TaxExemptionReasonCode>VATEX-EU-132</cbc:TaxExemptionReasonCode>"))


def test_exempt_exactly_one_breakdown_counts_every_tax_total():
    e = as_cat(ubl(vat="0", gross="20", payable="20"), "E", reason="<cbc:TaxExemptionReason>x</cbc:TaxExemptionReason>")
    second = (b'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">0</cbc:TaxAmount><cac:TaxSubtotal><cac:TaxCategory><cbc:ID>E</cbc:ID>'
              b'</cac:TaxCategory></cac:TaxSubtotal></cac:TaxTotal><cac:LegalMonetaryTotal>')
    assert "BR-E-01" in vat_codes(e.replace(b"<cac:LegalMonetaryTotal>", second))


def test_document_level_allowance_category_and_rate():
    allowance = ('<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:Amount currencyID="EUR">4</cbc:Amount>'
                 '<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>{}</cbc:Percent></cac:TaxCategory></cac:AllowanceCharge>')
    ok = ubl(allowance=allowance.format("25"), net="20", taxable="16", vat="4", gross="20", payable="20")
    ok = ok.replace(b"<cbc:TaxExclusiveAmount currencyID=\"EUR\">20<", b"<cbc:AllowanceTotalAmount currencyID=\"EUR\">4</cbc:AllowanceTotalAmount><cbc:TaxExclusiveAmount currencyID=\"EUR\">16<")
    assert vat_codes(ok) == []
    bad = ubl(allowance=allowance.format("0"), net="20", taxable="16", vat="4", gross="20", payable="20")
    assert "BR-S-06" in vat_codes(bad)


def test_cii_exemption_fields_are_read():
    e = CII.replace(b"<ram:CategoryCode>S</ram:CategoryCode>", b"<ram:CategoryCode>E</ram:CategoryCode>")
    # the fixture keeps its 19% rate and VAT amount, so only the rate, amount and reason rules fire
    assert vat_codes(e) == ["BR-E-05", "BR-E-09", "BR-E-10"]


def test_rules_are_listed_and_can_be_switched_off():
    assert all(f"BR-{c}-{n:02d}" in RULES for c in "SZE" for n in range(1, 11))
    assert vat_codes(ubl().replace(SELLER_VAT, b""), vat_categories=False) == []


def test_cli_skip_vat_categories(tmp_path, capsys):
    from einvoice_csv.cli import main
    f = tmp_path / "e.xml"
    f.write_bytes(ubl().replace(SELLER_VAT, b""))
    assert main(["check", str(f)]) == 1
    assert "BR-S-02" in capsys.readouterr().out
    assert main(["check", "--skip-vat-categories", str(f)]) == 0
