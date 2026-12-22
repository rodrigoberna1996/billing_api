# Manejo de errores

Todas las respuestas de error de timbrado usan la misma forma en `detail` (ver `app/interfaces/api/cfdi_error_response.py`):

```json
{
  "detail": {
    "message": "Texto principal del error",
    "type": "validation_error | schema_error | sat_error | pac_error",
    "code": "Código (SAT, de validación o HTTP)",
    "errors": [{ "field": "ruta.del.campo o null", "code": "...", "message": "..." }],
    "hint": "Sugerencia para corregirlo"
  }
}
```

## Tipos

### `schema_error` (HTTP 422)

El JSON no coincide con `FacturifyCartaPorteRequest` (Pydantic). `errors[].field` indica la ruta, p. ej. `factura.Complemento.CartaPorte.Ubicaciones.0.Domicilio.Estado`.

### `validation_error` (HTTP 422)

Reglas de negocio y SAT revisadas **antes** de llamar al PAC (`app/application/services/carta_porte_validation.py`), p. ej. RFC de ubicación vacío o `DistanciaRecorrida` faltante en un Destino.

```json
{
  "detail": {
    "message": "Los datos enviados no cumplen las validaciones requeridas para timbrar.",
    "type": "validation_error",
    "code": "required",
    "errors": [
      {
        "field": "factura.Complemento.CartaPorte.Ubicaciones[1]",
        "code": "required",
        "message": "La distancia recorrida es obligatoria en ubicaciones de tipo Destino (mínimo 0.01 km)."
      }
    ],
    "hint": "La distancia recorrida es obligatoria en ubicaciones de tipo Destino (mínimo 0.01 km)."
  }
}
```

### `sat_error` / `pac_error`

FacturaloPlus rechazó el timbrado o la cancelación. `FacturaloPlusClient` extrae el código SAT del mensaje (`[CP147]: ...`); si el código empieza con `CP` o `CFDI` el tipo es `sat_error`, si no, `pac_error`.

Como el timbrado corre en background, estos errores no llegan en la respuesta del `POST`: quedan en el log y la factura pasa a estado fallido (consultar con `GET /v1/cfdi/{invoice_id}`). Sí llegan directo en la cancelación (`PUT /v1/cfdi/{cfdi_uuid}/cancel`).

```json
{
  "detail": {
    "message": "El campo DomicilioFiscalReceptor del receptor, debe encontrarse en la lista de RFC inscritos no cancelados en el SAT.",
    "type": "sat_error",
    "code": "CFDI40147",
    "errors": [{ "field": null, "code": "CFDI40147", "message": "..." }],
    "hint": "El CP fiscal del receptor debe coincidir con el registrado en el SAT o con LugarExpedicion si usa XAXX."
  }
}
```

## Códigos con sugerencia específica

| Código | Sugerencia |
| --- | --- |
| `CP104` | Moneda MXN en ingreso; XXX solo en traslados |
| `CP107` | En traslado el receptor debe ser el mismo RFC que el emisor |
| `CP115` | El complemento debe ser Carta Porte 3.1 |
| `CP147` | CP, estado, municipio y colonia deben corresponder al catálogo SAT |
| `CP184` | Agregar remolque o usar una configuración vehicular sin remolque |
| `CFDI40130` | Público en general: `InformacionGlobal` se agrega automáticamente |
| `CFDI40147` | CP fiscal del receptor igual al del SAT (o `LugarExpedicion` con XAXX) |
| `CFDI40148` | Nombre y CP del receptor deben coincidir con el SAT |
| `500` | Error interno del PAC: verificar CSD (keyPEM/cerPEM) vigentes |

Otros `CP*` y `CFDI*` reciben una sugerencia genérica.

## Errores de red

Fallos de conexión con FacturaloPlus se reintentan con backoff exponencial; si persisten se reportan con `code = "network_error"`.

## Recomendaciones

1. Probar en sandbox (`FACTURALO_BASE_URL=https://dev.facturaloplus.com`) antes de producción.
2. Revisar los logs `FacturaloPlus error code=... sat_code=...` para ver la respuesta completa del PAC.
3. Para códigos sin sugerencia, consultar la matriz de errores de Carta Porte 3.1 y CFDI 4.0 del SAT.
