"""UBL 2.1 Invoice and CreditNote (Peppol BIS Billing 3, XRechnung UBL, ...)."""

from __future__ import annotations

from decimal import Decimal
from xml.etree import ElementTree as ET

from .model import Charge, Invoice, Line, Totals, VatBreakdown
from .xmlutil import attr, dec, kid, kids, local, text


def _party(el: ET.Element | None) -> tuple[str, str]:
    party = kid(el, "Party")
    name = text(party, "PartyLegalEntity", "RegistrationName") or text(party, "PartyName", "Name")
    vat = ""
    for ts in kids(party, "PartyTaxScheme"):
        if text(ts, "TaxScheme", "ID").upper() in ("VAT", ""):
            vat = text(ts, "CompanyID")
            break
    return name, vat


def _tax_registration(el: ET.Element | None) -> str:
    """BT-32: a PartyTaxScheme of the seller whose scheme is not VAT."""
    for ts in kids(kid(el, "Party"), "PartyTaxScheme"):
        if text(ts, "TaxScheme", "ID").upper() not in ("VAT", ""):
            return text(ts, "CompanyID")
    return ""


def _charge(el: ET.Element, problems: list[str]) -> Charge:
    flag = text(el, "ChargeIndicator").lower()
    return Charge(flag == "true", dec(kid(el, "Amount"), problems, "AllowanceCharge/Amount"), dec(kid(el, "BaseAmount"), problems),
                  dec(kid(el, "MultiplierFactorNumeric"), problems), text(el, "AllowanceChargeReason"),
                  text(el, "TaxCategory", "ID"), dec(kid(el, "TaxCategory", "Percent"), problems))


def read(root: ET.Element) -> Invoice:
    p: list[str] = []
    inv = Invoice(syntax="ubl", kind=local(root), problems=p)
    inv.id = text(root, "ID")
    inv.type_code = text(root, "InvoiceTypeCode") or text(root, "CreditNoteTypeCode")
    inv.issue_date = text(root, "IssueDate")
    inv.due_date = text(root, "DueDate") or text(root, "PaymentMeans", "PaymentDueDate")
    inv.currency = text(root, "DocumentCurrencyCode")
    inv.buyer_reference = text(root, "BuyerReference")
    inv.seller, inv.seller_vat = _party(kid(root, "AccountingSupplierParty"))
    inv.buyer, inv.buyer_vat = _party(kid(root, "AccountingCustomerParty"))
    inv.seller_tax_registration = _tax_registration(kid(root, "AccountingSupplierParty"))
    inv.seller_tax_representative_vat = text(root, "TaxRepresentativeParty", "PartyTaxScheme", "CompanyID")
    inv.iban = text(root, "PaymentMeans", "PayeeFinancialAccount", "ID")
    inv.payment_terms = " ".join(text(root, "PaymentTerms", "Note").split())

    for ac in kids(root, "AllowanceCharge"):
        inv.doc_charges.append(_charge(ac, p))

    # BT-110 is the TaxTotal in the document currency; a second TaxTotal may carry the accounting currency
    cur = inv.currency
    totals = kids(root, "TaxTotal")
    for t in totals:
        inv.tax_totals.append((dec(kid(t, "TaxAmount"), p, "TaxTotal/TaxAmount"), attr(kid(t, "TaxAmount"), "currencyID")))
    in_cur = [t for t in totals if not cur or attr(kid(t, "TaxAmount"), "currencyID") in ("", cur)]
    tax_amount = None
    if len(in_cur) == 1:
        tax_amount = dec(kid(in_cur[0], "TaxAmount"), p)
    for t in totals:
        for st in kids(t, "TaxSubtotal"):
            inv.vat_categories_all.append(text(st, "TaxCategory", "ID"))
    for t in in_cur[:1] if len(in_cur) == 1 else totals[:1]:
        for st in kids(t, "TaxSubtotal"):
            cat = kid(st, "TaxCategory")
            inv.vat.append(VatBreakdown(text(cat, "ID"), dec(kid(cat, "Percent"), p), dec(kid(st, "TaxableAmount"), p, "TaxableAmount"),
                                        dec(kid(st, "TaxAmount"), p, "TaxSubtotal/TaxAmount"),
                                        text(cat, "TaxExemptionReason"), text(cat, "TaxExemptionReasonCode")))
    lm = kid(root, "LegalMonetaryTotal")
    inv.totals = Totals(
        lines=dec(kid(lm, "LineExtensionAmount"), p, "LineExtensionAmount"),
        allowances=dec(kid(lm, "AllowanceTotalAmount"), p),
        charges=dec(kid(lm, "ChargeTotalAmount"), p),
        tax_exclusive=dec(kid(lm, "TaxExclusiveAmount"), p, "TaxExclusiveAmount"),
        tax=tax_amount,
        tax_inclusive=dec(kid(lm, "TaxInclusiveAmount"), p, "TaxInclusiveAmount"),
        prepaid=dec(kid(lm, "PrepaidAmount"), p),
        rounding=dec(kid(lm, "PayableRoundingAmount"), p),
        payable=dec(kid(lm, "PayableAmount"), p, "PayableAmount"),
    )
    for el in root:
        if local(el) in ("InvoiceLine", "CreditNoteLine"):
            ln = Line(id=text(el, "ID"))
            q = kid(el, "InvoicedQuantity")
            if q is None:  # an Element with no children is falsy, so no "or" here
                q = kid(el, "CreditedQuantity")
            ln.quantity = dec(q, p, "Quantity")
            ln.unit = attr(q, "unitCode")
            ln.net = dec(kid(el, "LineExtensionAmount"), p, "LineExtensionAmount")
            item = kid(el, "Item")
            ln.name = text(item, "Name") or text(item, "Description")
            ln.vat_category = text(item, "ClassifiedTaxCategory", "ID")
            ln.vat_percent = dec(kid(item, "ClassifiedTaxCategory", "Percent"), p)
            price = kid(el, "Price")
            ln.price = dec(kid(price, "PriceAmount"), p, "PriceAmount")
            ln.base_quantity = dec(kid(price, "BaseQuantity"), p)
            ln.charges = [_charge(c, p) for c in kids(el, "AllowanceCharge")]
            inv.lines.append(ln)
    return inv
