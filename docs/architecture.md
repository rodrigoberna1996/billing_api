# Arquitectura

El servicio sigue principios de arquitectura hexagonal:

- **Dominio (`app/domain`)**: entidades puras (`Invoice`, `Shipment`, `Party`) y enums de negocio.
- **Aplicación (`app/application`)**: DTOs de entrada/salida (`FacturifyCartaPorteRequest` es el formato de entrada; el nombre es histórico), puertos (`CFDIProvider`, repositorios) y servicios (`carta_porte_validation`, `certificate_tools`).
- **Infraestructura (`app/infrastructure`)**: ORM SQLAlchemy, repositorios, unidad de trabajo, `FacturaloPlusClient` (HTTPX + tenacity), `LogisticsClient` y el mapeador `FacturaloPayloadBuilder`.
- **Interfaces (`app/interfaces`)**: routers FastAPI, dependencias (`deps.py`), autenticación interna y manejadores de error.

## Integración con FacturaloPlus

- Documentación: [facturaloplus.com/developers](https://facturaloplus.com/developers).
- Endpoints utilizados:
  - `POST /api/rest/servicio/timbrarJSON2`: timbrado con plantilla PDF (`FACTURALO_PDF_PLANTILLA`).
  - `POST /api/rest/servicio/timbrarJSON3`: timbrado sin plantilla.
  - Cancelación de CFDI con el CSD en base64.
- El payload es JSON SAT-nativo en base64: `Comprobante` (CFDI 4.0 + `CartaPorte31`), `CamposPDF` (datos solo para la representación impresa) y `logo`.
- Éxito de timbrado: `code = "200"`. Éxito de cancelación: `201`/`202`. Cualquier otro código se convierte en `ExternalServiceError` con el código SAT extraído del mensaje (p. ej. `CP147`, `CFDI40147`).
- Reintentos exponenciales solo ante errores de conexión (no se reintenta un rechazo del SAT).

## Modelo de datos

| Tabla | Objetivo |
| --- | --- |
| `invoices` | Facturas: estatus, serie/folio, UUID fiscal, XML/PDF, snapshot del formulario |
| `invoice_settings` | Serie y folio configurables desde "Mi cuenta" |
| `clients` | Receptores |

Los borradores del formulario viven en Redis (`/v1/drafts`), no en PostgreSQL.

## Flujo de timbrado

1. El router `carta_porte` recibe `FacturifyCartaPorteRequest` y lo valida con Pydantic y con `carta_porte_validation`.
2. Se crea la factura en estado pendiente con un folio de `invoices_folio_seq`.
3. `FacturaloPayloadBuilder` construye el payload; el emisor viene en el request y `FACTURALO_EMISOR_*` es solo respaldo.
4. Un background task invoca `FacturaloPlusClient`. Si timbra, guarda UUID/XML/PDF y notifica a adrh_logistics (`LogisticsClient`); si falla, marca la factura como fallida y libera el folio cuando es el último emitido.
5. El cliente consulta el resultado con `GET /v1/cfdi/{invoice_id}` o `GET /v1/cfdi/by-trip/{trip_id}`.
