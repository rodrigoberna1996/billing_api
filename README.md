# Billing API (Carta Porte)

Microservicio FastAPI (arquitectura hexagonal) que timbra CFDI 4.0 con complemento **Carta Porte 3.1** a través del PAC **[FacturaloPlus](https://facturaloplus.com/developers)**. Lo consume `adrh_logistics` / `adrh_logistics_frontend`.

> Nota de nombres: el formato de entrada conserva el nombre histórico "Facturify" (`FacturifyCartaPorteRequest`, `POST /v1/cfdi/carta-porte/facturify`, `/api/v1/facturify/empresa`) por compatibilidad con los clientes. Ya no hay integración con Facturify: todo el timbrado y la cancelación van a FacturaloPlus.

## Requisitos

- Python 3.11+
- PostgreSQL 16 y Redis accesibles según `DATABASE_URL` y `REDIS_URL` (el `docker-compose.yml` solo levanta la API, en la red externa `docker_default`)
- Entorno virtual (`python -m venv .venv`)

## Puesta en marcha

```bash
cp .env.example .env
make install
make upgrade   # migraciones
make run
```

La API queda en `http://localhost:8000`, con documentación interactiva en `/docs` y `/redoc`.

## Variables clave

Ver `.env.example` para la lista completa.

| Variable | Uso |
| --- | --- |
| `DATABASE_URL` | Cadena asyncpg de PostgreSQL |
| `REDIS_URL` | Borradores del formulario de factura |
| `INTERNAL_API_KEY` | Autenticación servidor-a-servidor (requerida en todos los routers salvo `/health`) |
| `FACTURALO_BASE_URL` | `https://dev.facturaloplus.com` (sandbox) o `https://app.facturaloplus.com` (producción) |
| `FACTURALO_API_KEY` | API key de FacturaloPlus |
| `FACTURALO_KEY_PEM` / `FACTURALO_CER_PEM` | CSD en PEM para timbrar |
| `FACTURALO_CSD_KEY_B64` / `FACTURALO_CSD_CER_B64` / `FACTURALO_CSD_PASSWORD` | CSD para cancelar |
| `FACTURALO_CSD_SERIAL` | `NoCertificado` del XML (opcional) |
| `FACTURALO_EMISOR_*` | Emisor de **respaldo**; el emisor real llega en cada request desde "Mi cuenta" de adrh_logistics |
| `FACTURALO_PDF_PLANTILLA` | Plantilla PDF (`timbrarJSON2`); vacía usa `timbrarJSON3` |
| `FACTURALO_LOGO_PATH` | Logo del PDF |
| `FACTURALO_TIMEOUT` | Timeout HTTP hacia FacturaloPlus (segundos) |
| `LOGISTICS_API_URL` / `LOGISTICS_API_KEY` | Callback a adrh_logistics al terminar el timbrado |

## Endpoints

Todos bajo `INTERNAL_API_KEY` excepto `/health`.

| Método y ruta | Descripción |
| --- | --- |
| `POST /v1/cfdi/carta-porte/facturify` | Valida, reserva folio y encola el timbrado; responde `202` con `status=pending` |
| `GET /v1/cfdi/{invoice_id}` | Estado de una factura |
| `GET /v1/cfdi/by-trip/{trip_id}` | Historial de facturas de un viaje |
| `GET /v1/cfdi/{invoice_id}/form-template` | Formulario guardado al timbrar |
| `GET /v1/cfdi/by-receptor/{rfc}/last-form` | Último formulario usado con ese receptor (prellenado) |
| `PUT /v1/cfdi/{cfdi_uuid}/cancel` | Cancelación ante FacturaloPlus |
| `GET /v1/cfdi/{cfdi_uuid}/pdf` · `/xml` · `/zip` | Descarga de comprobantes |
| `POST/GET/PUT/DELETE /v1/drafts…` | Borradores del formulario (Redis) |
| `GET/PUT /v1/settings/invoice` | Serie y folio de facturación |
| `GET /v1/clients` | Receptores |
| `POST /v1/mercancias…` | Carga de mercancías |
| `POST /v1/certificates…` | Utilidades de CSD |
| `GET /api/v1/facturify/empresa/` | Emisor de respaldo configurado en `.env` (no llama a ningún PAC) |
| `GET /health` | Salud del servicio |

Ejemplo de request: `examples/carta_porte_facturify_format.json`.

## Flujo de timbrado

1. `POST /v1/cfdi/carta-porte/facturify` recibe `FacturifyCartaPorteRequest` (emisor, receptor, factura con `Complemento.CartaPorte`).
2. `carta_porte_validation` aplica reglas SAT/Carta Porte; si fallan responde `422` con el detalle por campo.
3. Se persiste la factura con un folio de la secuencia `invoices_folio_seq` (la serie/folio del request se ignora).
4. `FacturaloPayloadBuilder` (`app/infrastructure/mappers/facturalo_payload.py`) arma el JSON SAT-nativo (`Comprobante` + `CartaPorte31` + `CamposPDF` + logo).
5. En background, `FacturaloPlusClient` llama `timbrarJSON2` (con plantilla) o `timbrarJSON3`. Si timbra, guarda UUID, XML y PDF y notifica a adrh_logistics; si falla, marca la factura como fallida y libera el folio si era el último.

## Pruebas

```bash
make test
```

## Más documentación

- `docs/architecture.md`: capas y modelo de datos
- `docs/error_handling.md`: formato de errores
- `docs/debugging_requests.md`: cómo depurar requests
