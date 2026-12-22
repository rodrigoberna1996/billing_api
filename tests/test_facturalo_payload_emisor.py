"""Verifica que el emisor recibido en el request (gestionado desde Mi cuenta en
adrh_logistics) tenga prioridad sobre FACTURALO_EMISOR_* del entorno, con
respaldo campo a campo cuando el request no envía `emisor` o viene incompleto.
"""
from app.application.dtos.facturify_format import FacturifyCartaPorteRequest
from app.infrastructure.mappers.facturalo_payload import FacturaloPayloadBuilder

_EXAMPLE = FacturifyCartaPorteRequest.model_config["json_schema_extra"]["examples"][0]


def _builder() -> FacturaloPayloadBuilder:
    return FacturaloPayloadBuilder(
        emisor_rfc="ENV010101ENV",
        emisor_nombre="EMPRESA DEL ENV",
        emisor_regimen="601",
        emisor_cp="00000",
    )


def test_resolve_emisor_prefers_request_over_env() -> None:
    request = FacturifyCartaPorteRequest.model_validate(
        {
            **_EXAMPLE,
            "emisor": {
                "rfc": "ALO161103C77",
                "razon_social": "ADRH LOGISTICS SA DE CV",
                "cp": "76800",
                "regimen_fiscal": "601",
            },
        }
    )
    rfc, nombre, regimen, cp = _builder().resolve_emisor(request)

    assert rfc == "ALO161103C77"
    assert nombre == "ADRH LOGISTICS SA DE CV"
    assert regimen == "601"
    assert cp == "76800"


def test_resolve_emisor_falls_back_to_env_when_missing() -> None:
    request = FacturifyCartaPorteRequest.model_validate(_EXAMPLE)
    rfc, nombre, regimen, cp = _builder().resolve_emisor(request)

    assert rfc == "ENV010101ENV"
    assert nombre == "EMPRESA DEL ENV"
    assert regimen == "601"
    assert cp == "00000"


def test_resolve_emisor_falls_back_per_field() -> None:
    request = FacturifyCartaPorteRequest.model_validate(
        {
            **_EXAMPLE,
            "emisor": {"rfc": "ALO161103C77"},
        }
    )
    rfc, nombre, regimen, cp = _builder().resolve_emisor(request)

    assert rfc == "ALO161103C77"
    assert nombre == "EMPRESA DEL ENV"
    assert regimen == "601"
    assert cp == "00000"


def test_build_campos_pdf_includes_emisor_contacto() -> None:
    """Dirección/teléfono/correo del emisor van a CamposPDF (representación impresa)."""
    request = FacturifyCartaPorteRequest.model_validate(
        {
            **_EXAMPLE,
            "emisor": {
                "rfc": "ALO161103C77",
                "razon_social": "ADRH LOGISTICS SA DE CV",
                "cp": "76800",
                "regimen_fiscal": "601",
                "direccion": "Av. Industria 123, Col. Centro, Querétaro, Qro.",
                "telefono": "4421234567",
                "correo": "facturacion@adrh.mx",
            },
        }
    )
    payload = _builder().build(request)
    campos = payload["CamposPDF"]

    assert campos["calleEmisor"] == "Av. Industria 123, Col. Centro, Querétaro, Qro."
    assert campos["codigoPostalEmisor"] == "76800"
    assert campos["telefonoEmisor"] == "4421234567"
    assert campos["emailEmisor"] == "facturacion@adrh.mx"
    assert campos["correoEmisor"] == "facturacion@adrh.mx"

    request = FacturifyCartaPorteRequest.model_validate(
        {
            **_EXAMPLE,
            "emisor": {
                "rfc": "ALO161103C77",
                "razon_social": "ADRH LOGISTICS SA DE CV",
                "cp": "76800",
                "regimen_fiscal": "624",
            },
        }
    )
    payload = _builder().build(request)

    comprobante = payload["Comprobante"]
    assert comprobante["Emisor"]["Rfc"] == "ALO161103C77"
    assert comprobante["Emisor"]["Nombre"] == "ADRH LOGISTICS SA DE CV"
    assert comprobante["Emisor"]["RegimenFiscal"] == "624"
    assert comprobante["LugarExpedicion"] == "76800"


def test_build_includes_condiciones_de_pago_when_present() -> None:
    request = FacturifyCartaPorteRequest.model_validate(
        {
            **_EXAMPLE,
            "factura": {
                **_EXAMPLE["factura"],
                "condiciones_de_pago": "  30 días  ",
            },
        }
    )
    payload = _builder().build(request)
    assert payload["Comprobante"]["CondicionesDePago"] == "30 días"


def test_build_omits_condiciones_de_pago_when_empty() -> None:
    request = FacturifyCartaPorteRequest.model_validate(_EXAMPLE)
    payload = _builder().build(request)
    assert "CondicionesDePago" not in payload["Comprobante"]

    request_blank = FacturifyCartaPorteRequest.model_validate(
        {
            **_EXAMPLE,
            "factura": {**_EXAMPLE["factura"], "condiciones_de_pago": "   "},
        }
    )
    payload_blank = _builder().build(request_blank)
    assert "CondicionesDePago" not in payload_blank["Comprobante"]


def _request_con_ubicaciones(nombres: list[str | None]) -> FacturifyCartaPorteRequest:
    """Ejemplo con un Origen y N destinos; `nombres[0]` es el del origen."""
    cp = _EXAMPLE["factura"]["Complemento"]["CartaPorte"]
    base = cp["Ubicaciones"]["Ubicacion"]
    origen = {**base[0], "NombreRemitenteDestinatario": nombres[0]}
    # El ejemplo del DTO puede traer solo el Origen: se derivan los destinos de él.
    destino_base = next(
        (u for u in base if u["TipoUbicacion"] == "Destino"),
        {**base[0], "TipoUbicacion": "Destino", "DistanciaRecorrida": 100},
    )
    destinos = [
        {
            **destino_base,
            "IDUbicacion": f"DE{i:06d}",
            "NombreRemitenteDestinatario": n,
        }
        for i, n in enumerate(nombres[1:], start=1)
    ]
    return FacturifyCartaPorteRequest.model_validate(
        {
            **_EXAMPLE,
            "factura": {
                **_EXAMPLE["factura"],
                "Complemento": {
                    **_EXAMPLE["factura"]["Complemento"],
                    "CartaPorte": {**cp, "Ubicaciones": {"Ubicacion": [origen, *destinos]}},
                },
            },
        }
    )


def test_build_sends_nombre_remitente_destinatario_to_xml() -> None:
    request = _request_con_ubicaciones(["REMITENTE SA DE CV", "DESTINATARIO SA DE CV", None])
    payload = _builder().build(request)
    ubicaciones = payload["Comprobante"]["Complemento"][0]["CartaPorte31"]["Ubicaciones"]["Ubicacion"]

    assert ubicaciones[0]["NombreRemitenteDestinatario"] == "REMITENTE SA DE CV"
    assert ubicaciones[1]["NombreRemitenteDestinatario"] == "DESTINATARIO SA DE CV"
    assert "NombreRemitenteDestinatario" not in ubicaciones[2]


def test_build_campos_pdf_includes_nombre_and_all_destinos() -> None:
    request = _request_con_ubicaciones(["REMITENTE SA DE CV", "DEST UNO", "DEST DOS"])
    campos = _builder().build(request)["CamposPDF"]

    assert campos["CartaPorte_Origen"].startswith("REMITENTE SA DE CV - ")
    destinos = campos["CartaPorte_Destino"].split(" | ")
    assert len(destinos) == 2
    assert destinos[0].startswith("DEST UNO - ")
    assert destinos[1].startswith("DEST DOS - ")


def test_build_campos_pdf_without_nombre_keeps_address_only() -> None:
    request = _request_con_ubicaciones([None, None])
    campos = _builder().build(request)["CamposPDF"]

    assert " - " not in campos["CartaPorte_Origen"]
    assert " | " not in campos["CartaPorte_Destino"]
    assert campos["CartaPorte_Destino"]


def test_build_ignores_serie_folio_from_request() -> None:
    """Serie/Folio ya no se toman del formulario: los asigna billing_api

    (invoices_folio_seq) tras crear la factura, para garantizar un folio
    consecutivo único y evitar condiciones de carrera.
    """
    request = FacturifyCartaPorteRequest.model_validate(
        {**_EXAMPLE, "factura": {**_EXAMPLE["factura"], "serie": "CPT", "folio": "999"}}
    )
    payload = _builder().build(request)

    comprobante = payload["Comprobante"]
    assert "Serie" not in comprobante
    assert "Folio" not in comprobante
