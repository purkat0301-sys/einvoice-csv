"""Detect the syntax of an XML file and read it into the common model."""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

from . import cii, ubl
from .model import Invoice
from .xmlutil import ReadError, local, parse

MAX_BYTES = 50 * 1024 * 1024


def from_element(root: ET.Element) -> Invoice:
    name = local(root)
    if name in ("Invoice", "CreditNote"):
        return ubl.read(root)
    if name == "CrossIndustryInvoice":
        return cii.read(root)
    raise ReadError(f"unsupported root element <{name}> (expected Invoice, CreditNote or CrossIndustryInvoice)")


def from_bytes(data: bytes) -> Invoice:
    return from_element(parse(data))


def from_path(path: str | Path) -> Invoice:
    p = Path(path)
    if p.stat().st_size > MAX_BYTES:
        raise ReadError("file is larger than 50 MB")
    return from_bytes(p.read_bytes())
