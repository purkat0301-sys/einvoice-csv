"""UN/CEFACT Cross Industry Invoice (Factur-X / ZUGFeRD, XRechnung CII, Peppol CII)."""

from __future__ import annotations

from xml.etree import ElementTree as ET

from .model import Charge, Invoice, Line, Totals, VatBreakdown
from .xmlutil import attr, dec, kid, kids, text


def _date(el: ET.Element | None) -> str:
    t = text(el, "DateTimeString") or text(el)
    fmt = attr(kid(el, "DateTimeString"), "format")
    if len(t) == 8 and t.isdigit() and fmt in ("", "102"):
        return f"{t[:4]}-{t[4:6]}-{t[6:]}"
    return t


def _vat_id(party: ET.Element | None) -> str:
    for reg in kids(party, "SpecifiedTaxRegistration"):
        i = kid(reg, "ID")
        if i is not None and attr(i, "schemeID") in ("VA", ""):
            return (i.text or "").strip()
    return ""


def _tax_id(party: ET.Element | None, scheme: str) -> str:
    for reg in kids(party, "SpecifiedTaxRegistration"):
        i = kid(reg, "ID")
        if i is not None and attr(i, "schemeID") == scheme:
            return (i.text or "").strip()
    return ""


def _charge(el: ET.Element, p: list[str]) -> Charge:
    flag = text(el, "ChargeIndicator", "Indicator").lower()
    tax = kid(el, "CategoryTradeTax")
    return Charge(flag == "true", dec(kid(el, "ActualAmount"), p, "ActualAmount"), dec(kid(el, "BasisAmount"), p), dec(kid(el, "CalculationPercent"), p), text(el, "Reason"),
                  text(tax, "CategoryCode"), dec(kid(tax, "RateApplicablePercent"), p))


def read(root: ET.Element) -> Invoice:
    p: list[str] = []
    inv = Invoice(syntax="cii", kind="Invoice", problems=p)
    doc = kid(root, "ExchangedDocument")
    inv.id = text(doc, "ID")
    inv.type_code = text(doc, "TypeCode")
    inv.issue_date = _date(kid(doc, "IssueDateTime"))
    tx = kid(root, "SupplyChainTradeTransaction")
    agree = kid(tx, "ApplicableHeaderTradeAgreement")
    settle = kid(tx, "ApplicableHeaderTradeSettlement")
    seller, buyer = kid(agree, "SellerTradeParty"), kid(agree, "BuyerTradeParty")
    inv.seller, inv.seller_vat = text(seller, "Name"), _vat_id(seller)
    inv.buyer, inv.buyer_vat = text(buyer, "Name"), _vat_id(buyer)
    inv.seller_tax_registration = _tax_id(seller, "FC")
    inv.seller_tax_representative_vat = _tax_id(kid(agree, "SellerTaxRepresentativeTradeParty"), "VA")
    inv.buyer_reference = text(agree, "BuyerReference")
    inv.currency = text(settle, "InvoiceCurrencyCode")
    inv.iban = text(settle, "SpecifiedTradeSettlementPaymentMeans", "PayeePartyCreditorFinancialAccount", "IBANID")
    terms = kid(settle, "SpecifiedTradePaymentTerms")
    inv.due_date = _date(kid(terms, "DueDateDateTime"))
    inv.payment_terms = " ".join(text(terms, "Description").split())
    for ac in kids(settle, "SpecifiedTradeAllowanceCharge"):
        inv.doc_charges.append(_charge(ac, p))
    for t in kids(settle, "ApplicableTradeTax"):
        inv.vat.append(VatBreakdown(text(t, "CategoryCode"), dec(kid(t, "RateApplicablePercent"), p), dec(kid(t, "BasisAmount"), p, "BasisAmount"),
                                    dec(kid(t, "CalculatedAmount"), p, "CalculatedAmount"), text(t, "ExemptionReason"), text(t, "ExemptionReasonCode")))
    ms = kid(settle, "SpecifiedTradeSettlementHeaderMonetarySummation")
    cur = inv.currency
    for t in kids(ms, "TaxTotalAmount"):
        inv.tax_totals.append((dec(t, p, "TaxTotalAmount"), attr(t, "currencyID")))
    in_cur = [t for t in kids(ms, "TaxTotalAmount") if not cur or attr(t, "currencyID") in ("", cur)]
    tax_total = dec(in_cur[0], p) if len(in_cur) == 1 else None
    inv.totals = Totals(
        lines=dec(kid(ms, "LineTotalAmount"), p, "LineTotalAmount"),
        allowances=dec(kid(ms, "AllowanceTotalAmount"), p),
        charges=dec(kid(ms, "ChargeTotalAmount"), p),
        tax_exclusive=dec(kid(ms, "TaxBasisTotalAmount"), p, "TaxBasisTotalAmount"),
        tax=tax_total,
        tax_inclusive=dec(kid(ms, "GrandTotalAmount"), p, "GrandTotalAmount"),
        prepaid=dec(kid(ms, "TotalPrepaidAmount"), p),
        rounding=dec(kid(ms, "RoundingAmount"), p),
        payable=dec(kid(ms, "DuePayableAmount"), p, "DuePayableAmount"),
    )
    for el in kids(tx, "IncludedSupplyChainTradeLineItem"):
        ln = Line(id=text(el, "AssociatedDocumentLineDocument", "LineID"))
        ln.name = text(el, "SpecifiedTradeProduct", "Name")
        la = kid(el, "SpecifiedLineTradeAgreement")
        np = kid(la, "NetPriceProductTradePrice")
        ln.price = dec(kid(np, "ChargeAmount"), p, "ChargeAmount")
        bq = kid(np, "BasisQuantity")
        ln.base_quantity = dec(bq, p)
        d = kid(el, "SpecifiedLineTradeDelivery", "BilledQuantity")
        ln.quantity = dec(d, p, "BilledQuantity")
        ln.unit = attr(d, "unitCode")
        ls = kid(el, "SpecifiedLineTradeSettlement")
        ln.net = dec(kid(ls, "SpecifiedTradeSettlementLineMonetarySummation", "LineTotalAmount"), p, "LineTotalAmount")
        tax = kid(ls, "ApplicableTradeTax")
        ln.vat_category = text(tax, "CategoryCode")
        ln.vat_percent = dec(kid(tax, "RateApplicablePercent"), p)
        ln.charges = [_charge(c, p) for c in kids(ls, "SpecifiedTradeAllowanceCharge")]
        inv.lines.append(ln)
    return inv
