import io
import logging
from decimal import Decimal

import httpx
from pycraftcore.application_configuration.enum.connector_type import ConnectorType
from pycraftcore.application_configuration.model import ApiConnector
from pycraftcore.authentication.model.auth_type import AuthType
from pycraftcore.authentication.model.no_auth import NoAuth

from kitchen_atelier.adapter.outbound.ingestion.ciqual_row_mapper import source_version_of
from kitchen_atelier.adapter.outbound.ingestion.ciqual_xml import ciqual_xml_rows
from kitchen_atelier.adapter.outbound.ingestion.http_ingredient_source import HttpIngredientSource

CONST = """﻿<?xml version="1.0" encoding="utf-8" ?>
<TABLE>
   <CONST><const_code> 327 </const_code><const_nom_fr> Energie, Règlement UE N° 1169/2011 (kJ/100 g) </const_nom_fr></CONST>
   <CONST><const_code> 328 </const_code><const_nom_fr> Energie, Règlement UE N° 1169/2011 (kcal/100 g) </const_nom_fr></CONST>
   <CONST><const_code> 333 </const_code><const_nom_fr> Energie, N x facteur Jones, avec fibres (kcal/100 g) </const_nom_fr></CONST>
   <CONST><const_code> 25000 </const_code><const_nom_fr> Protéines, N x facteur de Jones (g/100 g) </const_nom_fr></CONST>
   <CONST><const_code> 31000 </const_code><const_nom_fr> Glucides (g/100 g) </const_nom_fr></CONST>
   <CONST><const_code> 34100 </const_code><const_nom_fr> Fibres alimentaires (g/100 g) </const_nom_fr></CONST>
   <CONST><const_code> 40000 </const_code><const_nom_fr> Lipides (g/100 g) </const_nom_fr></CONST>
</TABLE>""".encode()

ALIM = """﻿<?xml version="1.0" encoding="utf-8" ?>
<TABLE>
   <ALIM>
      <alim_code> 11000 </alim_code><alim_nom_fr> Ail, cru </alim_nom_fr><alim_nom_eng> Garlic, raw </alim_nom_eng>
      <alim_nom_sci> Allium sativum </alim_nom_sci>
      <alim_grp_code> 02 </alim_grp_code><alim_ssgrp_code> 0201 </alim_ssgrp_code><alim_ssssgrp_code> 020101 </alim_ssssgrp_code>
   </ALIM>
   <ALIM>
      <alim_code> 20034 </alim_code><alim_nom_fr> Oignon, cru </alim_nom_fr>
      <alim_nom_sci missing=" " />
      <alim_grp_code> 02 </alim_grp_code><alim_ssgrp_code> 0201 </alim_ssgrp_code><alim_ssssgrp_code> 000000 </alim_ssssgrp_code>
   </ALIM>
</TABLE>""".encode()

GROUPS = """﻿<?xml version="1.0" encoding="utf-8" ?>
<TABLE>
   <ALIM_GRP>
      <alim_grp_code> 02 </alim_grp_code><alim_grp_nom_fr> fruits, légumes, légumineuses et oléagineux </alim_grp_nom_fr>
      <alim_ssgrp_code> 0201 </alim_ssgrp_code><alim_ssgrp_nom_fr> légumes </alim_ssgrp_nom_fr>
      <alim_ssssgrp_code> 020101 </alim_ssssgrp_code><alim_ssssgrp_nom_fr> légumes crus </alim_ssssgrp_nom_fr>
   </ALIM_GRP>
   <ALIM_GRP>
      <alim_grp_code> 02 </alim_grp_code><alim_grp_nom_fr> fruits, légumes, légumineuses et oléagineux </alim_grp_nom_fr>
      <alim_ssgrp_code> 0201 </alim_ssgrp_code><alim_ssgrp_nom_fr> légumes </alim_ssgrp_nom_fr>
      <alim_ssssgrp_code> 000000 </alim_ssssgrp_code><alim_ssssgrp_nom_fr> - </alim_ssssgrp_nom_fr>
   </ALIM_GRP>
</TABLE>""".encode()


def _compo(*values: tuple[str, str, str]) -> bytes:
    records = "".join(
        f"<COMPO><alim_code> {food} </alim_code><const_code> {const} </const_code>"
        f'<teneur> {value} </teneur><min missing=" " /><code_confiance> A </code_confiance></COMPO>'
        for food, const, value in values
    )
    return f'﻿<?xml version="1.0" encoding="utf-8" ?><TABLE>{records}</TABLE>'.encode()


COMPO = _compo(
    ("11000", "327", "456"),
    ("11000", "328", "109"),
    ("11000", "333", "112"),
    ("11000", "25000", "5,31"),
    ("11000", "31000", "18,6"),
    ("11000", "34100", "4,1"),
    ("11000", "40000", "&lt; 0,5"),
    ("20034", "328", "39"),
    ("20034", "25000", "1,1"),
    ("20034", "31000", "6,25"),
    ("20034", "40000", "traces"),
    ("99999", "328", "1"),
)

URL = "https://zenodo.test/records/17550133/files/{table}_2025_11_03.xml?download=1"


def test_joins_the_tables_into_one_row_per_food_with_the_spreadsheets_columns() -> None:
    header, rows = ciqual_xml_rows(CONST, ALIM, io.BytesIO(COMPO), GROUPS)

    assert header[:3] == ["alim_code", "alim_nom_fr", "alim_nom_sci"]
    assert header.index("Energie, Règlement UE N° 1169/2011 (kcal/100 g)") < header.index(
        "Energie, N x facteur Jones, avec fibres (kcal/100 g)"
    )
    garlic, onion = rows
    assert garlic["alim_nom_fr"] == "Ail, cru"
    assert garlic["alim_nom_sci"] == "Allium sativum"
    assert garlic["alim_ssgrp_nom_fr"] == "légumes"
    assert garlic["Energie, Règlement UE N° 1169/2011 (kcal/100 g)"] == "109"
    assert garlic["Lipides (g/100 g)"] == "< 0,5"
    assert onion["alim_nom_sci"] is None
    assert onion["alim_ssssgrp_nom_fr"] is None
    assert onion["Lipides (g/100 g)"] == "traces"


def test_reads_the_foods_without_the_groups_file() -> None:
    _, rows = ciqual_xml_rows(CONST, ALIM, io.BytesIO(COMPO))

    assert [row["alim_grp_nom_fr"] for row in rows] == [None, None]


def test_names_the_edition_after_the_year_in_its_address() -> None:
    assert source_version_of(URL) == "Ciqual 2025"
    assert source_version_of(
        "https://zenodo.org/records/4770600/files/Table%20Ciqual%202020_FR.xls"
    ) == ("Ciqual 2020")
    assert source_version_of("https://www.data.gouv.fr/fr/datasets/r/bcdb7fec") == "Ciqual 2020"


def _connector(base_url: str) -> ApiConnector:
    return ApiConnector(
        name="ciqual",
        type=ConnectorType.api,
        auth=NoAuth(type=AuthType.none),
        base_url=base_url,
        timeout=5,
        retry=0,
    )


def _zenodo(with_groups: bool = True) -> tuple[httpx.MockTransport, list[str]]:
    files = {"const": CONST, "alim": ALIM, "compo": COMPO} | (
        {"alim_grp": GROUPS} if with_groups else {}
    )
    asked: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1].removesuffix("_2025_11_03.xml")
        asked.append(name)
        content = files.get(name)
        if content is None:
            return httpx.Response(404, request=request)
        return httpx.Response(200, content=content, request=request)

    return httpx.MockTransport(handle), asked


async def test_imports_the_xml_edition_named_by_a_table_placeholder() -> None:
    transport, asked = _zenodo()
    source = HttpIngredientSource(_connector(URL), logging.getLogger(__name__), transport=transport)

    foods = await source.fetch_all()

    assert sorted(asked) == ["alim", "alim_grp", "compo", "const"]
    garlic, onion = foods
    assert garlic.identity.ciqual_code == "11000"
    assert garlic.identity.name == "Ail, cru"
    assert garlic.source_version == "Ciqual 2025"
    assert garlic.classification.subgroup_name == "légumes"
    assert garlic.nutrition.energy.regulation_1169_kcal == Decimal(109)
    assert garlic.nutrition.energy.jones_with_fiber_kcal == Decimal(112)
    assert garlic.nutrition.macronutrients.protein_jones_g == Decimal("5.31")
    assert garlic.nutrition.macronutrients.fat_g == Decimal("0.5")
    assert onion.nutrition.macronutrients.fat_g is None


async def test_imports_the_xml_edition_when_the_groups_file_is_missing() -> None:
    transport, _ = _zenodo(with_groups=False)
    source = HttpIngredientSource(_connector(URL), logging.getLogger(__name__), transport=transport)

    foods = await source.fetch_all()

    assert [food.identity.name for food in foods] == ["Ail, cru", "Oignon, cru"]
    assert foods[0].classification.subgroup_name == ""
