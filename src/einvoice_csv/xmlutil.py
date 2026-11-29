"""Namespace-blind helpers over xml.etree, and a guarded parser."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET


class ReadError(ValueError):
    pass


_DOCTYPE = re.compile(rb"<!DOCTYPE", re.I)


def parse(data: bytes) -> ET.Element:
    if _DOCTYPE.search(data[:4096]) or b"<!ENTITY" in data[:65536]:
        raise ReadError("DOCTYPE and entity declarations are refused")
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ReadError(f"not well-formed XML: {exc}") from None


def local(el: ET.Element) -> str:
    t = el.tag
    return t.rsplit("}", 1)[1] if isinstance(t, str) and "}" in t else (t if isinstance(t, str) else "")


def kids(el: ET.Element | None, name: str) -> list[ET.Element]:
    if el is None:
        return []
    return [c for c in el if local(c) == name]


def kid(el: ET.Element | None, *path: str) -> ET.Element | None:
    cur = el
    for name in path:
        found = kids(cur, name)
        if not found:
            return None
        cur = found[0]
    return cur


def text(el: ET.Element | None, *path: str) -> str:
    e = kid(el, *path) if path else el
    return (e.text or "").strip() if e is not None else ""


def dec(el: ET.Element | None, problems: list[str], what: str = "") -> Decimal | None:
    if el is None:
        return None
    t = (el.text or "").strip()
    if not t:
        return None
    try:
        v = Decimal(t)
    except InvalidOperation:
        problems.append(f"{what or local(el)}: {t!r} is not a number")
        return None
    if not v.is_finite():
        problems.append(f"{what or local(el)}: {t!r} is not a finite number")
        return None
    return v


def attr(el: ET.Element | None, name: str) -> str:
    return el.get(name, "") if el is not None else ""
