"""The CIQUAL table as ANSES publishes it in XML: one file per table, joined back into spreadsheet-like rows.

`const` names the constituents ("Energie, Règlement UE N° 1169/2011 (kcal/100 g)", …), `alim` lists the foods,
`alim_grp` names their groups and `compo` holds one value per food and constituent. Each row comes out keyed by
the same column names as the spreadsheet edition, so `CiqualRowMapper` reads either.
"""

import xml.etree.ElementTree as ET
from collections.abc import Iterable
from typing import IO, Any

# The food columns, in the spreadsheet's order; constituents follow in the order `const` lists them.
_FOOD_COLUMNS: tuple[str, ...] = (
    "alim_code",
    "alim_nom_fr",
    "alim_nom_sci",
    "alim_grp_code",
    "alim_ssgrp_code",
    "alim_ssssgrp_code",
)
_GROUP_LEVELS: tuple[tuple[str, str], ...] = (
    ("alim_grp_code", "alim_grp_nom_fr"),
    ("alim_ssgrp_code", "alim_ssgrp_nom_fr"),
    ("alim_ssssgrp_code", "alim_ssssgrp_nom_fr"),
)


def ciqual_xml_rows(
    const: bytes, alim: bytes, compo: IO[bytes], groups: bytes | None = None
) -> tuple[list[str], list[dict[str, Any]]]:
    """The table's header and rows, one row per food."""
    constituents: dict[str, str] = {}
    for record in _records(const):
        code, name = record.get("const_code"), record.get("const_nom_fr")
        if code and name:
            constituents[code] = name
    group_names = _group_names(_records(groups)) if groups else {}

    rows: dict[str, dict[str, Any]] = {}
    for record in _records(alim):
        code = record.get("alim_code")
        if not code:
            continue
        row: dict[str, Any] = {column: record.get(column) for column in _FOOD_COLUMNS}
        for code_column, name_column in _GROUP_LEVELS:
            row[name_column] = group_names.get((code_column, record.get(code_column)))
        rows[code] = row

    for element in _elements(compo, "COMPO"):
        food = rows.get(_text(element.find("alim_code")) or "")
        name = constituents.get(_text(element.find("const_code")) or "")
        if food is not None and name is not None:
            food[name] = _text(element.find("teneur"))

    header = [*_FOOD_COLUMNS, *(name for _, name in _GROUP_LEVELS), *constituents.values()]
    return header, list(rows.values())


def _group_names(records: Iterable[dict[str, str | None]]) -> dict[tuple[str, str | None], str]:
    names: dict[tuple[str, str | None], str] = {}
    for record in records:
        for code_column, name_column in _GROUP_LEVELS:
            name = record.get(name_column)
            if record.get(code_column) and name and name != "-":
                names[(code_column, record.get(code_column))] = name
    return names


def _records(content: bytes) -> list[dict[str, str | None]]:
    """Each record of a small table file: its fields' trimmed text, None when missing."""
    root = ET.fromstring(content)
    return [{field.tag: _text(field) for field in record} for record in root]


def _elements(stream: IO[bytes], tag: str) -> Iterable[ET.Element]:
    # `compo` runs to tens of megabytes: read it as a stream and drop each record once used.
    events = ET.iterparse(stream, events=("start", "end"))
    _, root = next(events)
    for event, element in events:
        if event == "end" and element.tag == tag:
            yield element
            root.clear()


def _text(element: ET.Element | None) -> str | None:
    if element is None or element.text is None:
        return None
    text = element.text.strip()
    return text or None
