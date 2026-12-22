"""Nombre de los archivos descargables de un CFDI: `{SERIE}_{FOLIO}_{UUID}`.

Se llama directamente a las funciones del router inyectando un uow_factory falso
(los `Depends(...)` son solo valores por defecto).
"""
from __future__ import annotations

import asyncio
import base64
import io
import zipfile
from typing import Any

from app.interfaces.api.routers.carta_porte import (
    _document_basename,
    download_invoice_zip_endpoint,
    get_invoice_pdf_endpoint,
    get_invoice_xml_endpoint,
)

CFDI_UUID = "6f9619ff-8b86-d011-b42d-00c04fc964ff"
UUID_UP = CFDI_UUID.upper()


def _doc(serie: str | None = "CCP", folio: int | None = 103) -> dict:
    return {
        "pac_response": {},
        "cfdi_xml": "<cfdi:Comprobante/>",
        "cfdi_pdf_b64": base64.b64encode(b"%PDF-1.4").decode("ascii"),
        "serie": serie,
        "folio": folio,
    }


class _FakeRepo:
    def __init__(self, doc: dict | None) -> None:
        self._doc = doc

    async def get_pac_response_by_cfdi_uuid(self, cfdi_uuid: str) -> dict | None:
        return self._doc


class _FakeUow:
    def __init__(self, doc: dict | None) -> None:
        self.invoices = _FakeRepo(doc)

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        return None


def _factory(doc: dict | None):
    return lambda: _FakeUow(doc)


def _filename(response) -> str:
    cd = response.headers["content-disposition"]
    return cd.split('filename="', 1)[1].rstrip('"')


def test_basename_with_serie_and_folio() -> None:
    assert _document_basename(_doc(), CFDI_UUID) == f"CCP_103_{UUID_UP}"


def test_basename_falls_back_to_uuid_without_serie_or_folio() -> None:
    assert _document_basename(_doc(serie=None), CFDI_UUID) == UUID_UP
    assert _document_basename(_doc(serie="  "), CFDI_UUID) == UUID_UP
    assert _document_basename(_doc(folio=None), CFDI_UUID) == UUID_UP


def test_basename_sanitizes_serie() -> None:
    assert _document_basename(_doc(serie=' C/C"P '), CFDI_UUID) == f"CCP_103_{UUID_UP}"


def test_zip_name_and_entries_use_serie_folio_uuid() -> None:
    response = asyncio.run(
        download_invoice_zip_endpoint(cfdi_uuid=CFDI_UUID, uow_factory=_factory(_doc()))
    )
    base = f"CCP_103_{UUID_UP}"
    assert _filename(response) == f"{base}.zip"
    with zipfile.ZipFile(io.BytesIO(response.body)) as zf:
        assert sorted(zf.namelist()) == [f"{base}.pdf", f"{base}.xml"]


def test_pdf_and_xml_names_use_serie_folio_uuid() -> None:
    pdf = asyncio.run(
        get_invoice_pdf_endpoint(cfdi_uuid=CFDI_UUID, download=True, uow_factory=_factory(_doc()))
    )
    xml = asyncio.run(
        get_invoice_xml_endpoint(cfdi_uuid=CFDI_UUID, download=True, uow_factory=_factory(_doc()))
    )
    assert _filename(pdf) == f"CCP_103_{UUID_UP}.pdf"
    assert _filename(xml) == f"CCP_103_{UUID_UP}.xml"
