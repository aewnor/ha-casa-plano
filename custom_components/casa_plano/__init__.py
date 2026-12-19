"""Casa plano: el plano de la casa vive en HA (una imagen por área y la posición de cada dispositivo).

Patrón de Battery Notes: una entrada principal y una subentrada por cada entidad colocada.
Las imágenes de planta las sube el hub de pi-games-hub (casa_plano.subir_datos) o cualquier
instalación (casa_plano.subir_area, o el panel «Casa plano» de la barra lateral). Los
dispositivos se colocan tocando la imagen: no hace falta el hub.
"""

from __future__ import annotations

import base64
import binascii
import logging
from pathlib import Path
from types import MappingProxyType
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.service import async_register_admin_service

from .const import (CONF_DEVICE_ID, CONF_ENTITY_ID, DISPOSITIVO_JS, DOMAIN, PANEL_JS, PANEL_NOMBRE,
                    PANEL_URL, SUBENTRY_UBICACION, VERSION)
from .coordinator import CasaPlanoCoordinator, validar_area

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.IMAGE]
SERVICIO_SUBIR_AREA = "subir_area"
SERVICIO_SUBIR_DATOS = "subir_datos"
SERVICIO_UBICAR = "ubicar"
MAX_IMAGEN = 20 * 1024 * 1024  # bytes ya decodificados: una planta no necesita más y evita llenar el disco

type CasaPlanoConfigEntry = ConfigEntry[CasaPlanoCoordinator]


def _decodificar(valor: Any) -> bytes:
    try:
        datos = base64.b64decode(valor, validate=True)
    except (binascii.Error, TypeError, ValueError) as err:
        raise vol.Invalid("la imagen tiene que venir en base64") from err
    if len(datos) > MAX_IMAGEN:
        raise vol.Invalid(f"la imagen no puede pasar de {MAX_IMAGEN // (1024 * 1024)} MB")
    return datos


_AREA_DATOS = vol.Schema({
    vol.Required("id"): cv.string,
    vol.Optional("nombre"): cv.string,
    vol.Optional("nivel", default=0): vol.Coerce(int),
    vol.Optional("imagen"): _decodificar,
    vol.Optional("escala_m"): vol.Coerce(float),
    vol.Optional("marco_m"): vol.All([vol.Coerce(float)], vol.Length(min=4, max=4)),
}, extra=vol.REMOVE_EXTRA)

SCHEMA_SUBIR_AREA = vol.Schema({
    vol.Required("area"): cv.string,
    vol.Optional("nombre"): cv.string,
    vol.Optional("nivel", default=0): vol.Coerce(int),
    vol.Required("imagen"): _decodificar,
    vol.Optional("escala_m"): vol.Coerce(float),
    vol.Optional("marco_m"): vol.All([vol.Coerce(float)], vol.Length(min=4, max=4)),
    vol.Optional("marco_anterior_m"): vol.All([vol.Coerce(float)], vol.Length(min=4, max=4)),
})

SCHEMA_SUBIR_DATOS = vol.Schema({
    vol.Required("areas"): [_AREA_DATOS],
    vol.Required("dispositivos"): [dict],
})

SCHEMA_UBICAR = vol.Schema({
    vol.Required("entity_id"): cv.entity_id,
    vol.Required("area"): cv.string,
    vol.Required("u"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Required("v"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Optional("y"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=10))),
    vol.Optional("orientacion"): vol.Any(None, vol.Coerce(float)),
    vol.Optional("nombre"): vol.Any(None, cv.string),
    vol.Optional("icono"): vol.Any(None, cv.string),
    vol.Optional("modelo"): vol.Any(None, cv.string),
    vol.Optional("tipo"): vol.Any(None, cv.string),
    vol.Optional("quitar"): cv.boolean,
})


def _coordinador(hass: HomeAssistant) -> CasaPlanoCoordinator:
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        return entry.runtime_data
    raise HomeAssistantError("Casa plano no está configurado")


def _entrada(hass: HomeAssistant) -> CasaPlanoConfigEntry:
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        return entry
    raise HomeAssistantError("Casa plano no está configurado")


async def _sincronizar(hass: HomeAssistant, entry: CasaPlanoConfigEntry) -> None:
    """Si hay dispositivos sin subentrada (sensor e imagen), recarga una vez: el arranque las crea."""
    con_subentrada = {s.unique_id for s in entry.subentries.values()}
    if any(d["entity_id"] not in con_subentrada for d in entry.runtime_data.data["lista"]):
        await hass.config_entries.async_reload(entry.entry_id)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Servicios, comandos del panel y el panel «Casa plano» (una vez por arranque de HA)."""

    async def subir_area(call: ServiceCall) -> None:
        try:
            await _coordinador(hass).async_subir_area(
                call.data["area"], call.data.get("nombre"), call.data["nivel"], call.data["imagen"],
                call.data.get("escala_m"), call.data.get("marco_m"), call.data.get("marco_anterior_m"))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    async def subir_datos(call: ServiceCall) -> None:
        entry = _entrada(hass)
        try:
            await entry.runtime_data.async_subir_datos(call.data["areas"], call.data["dispositivos"])
        except (ValueError, KeyError) as err:
            raise HomeAssistantError(str(err)) from err
        await _sincronizar(hass, entry)

    async def ubicar(call: ServiceCall) -> None:
        entry = _entrada(hass)
        try:
            await entry.runtime_data.async_ubicar(dict(call.data))
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        await _sincronizar(hass, entry)

    # escriben ficheros e imágenes en el disco de HA: solo administradores, como el panel y sus comandos
    async_register_admin_service(hass, DOMAIN, SERVICIO_SUBIR_AREA, subir_area, schema=SCHEMA_SUBIR_AREA)
    async_register_admin_service(hass, DOMAIN, SERVICIO_SUBIR_DATOS, subir_datos, schema=SCHEMA_SUBIR_DATOS)
    async_register_admin_service(hass, DOMAIN, SERVICIO_UBICAR, ubicar, schema=SCHEMA_UBICAR)

    websocket_api.async_register_command(hass, ws_estado)
    websocket_api.async_register_command(hass, ws_imagen)

    www = Path(__file__).parent / "www"
    await hass.http.async_register_static_paths([
        StaticPathConfig(PANEL_JS, str(www / "casa-plano-panel.js"), False),
        StaticPathConfig(DISPOSITIVO_JS, str(www / "casa-plano-dispositivo.js"), False)])
    if "panel_custom" in hass.config.components:  # con el frontend de HA (en pruebas no lo hay)
        await panel_custom.async_register_panel(
            hass, frontend_url_path=PANEL_URL, webcomponent_name=PANEL_NOMBRE, module_url=f"{PANEL_JS}?v={VERSION}",
            sidebar_title="Casa plano", sidebar_icon="mdi:floor-plan", require_admin=True)
    if "frontend" in hass.config.components:
        frontend.add_extra_js_url(hass, f"{DISPOSITIVO_JS}?v={VERSION}")
    return True


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "casa_plano/estado"})
@websocket_api.async_response
async def ws_estado(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    try:
        data = _coordinador(hass).data
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "no_configurado", str(err))
        return
    connection.send_result(msg["id"], {"areas": list(data["areas"].values()), "dispositivos": data["lista"]})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "casa_plano/imagen", vol.Required("area"): cv.string})
@websocket_api.async_response
async def ws_imagen(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    try:
        coordinador = _coordinador(hass)
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "no_configurado", str(err))
        return
    area = msg["area"]
    try:
        validar_area(area)
    except ValueError as err:
        connection.send_error(msg["id"], "area_invalida", str(err))
        return
    if area not in coordinador.data["areas"]:
        connection.send_error(msg["id"], "area_desconocida", "área desconocida")
        return
    try:
        png = await coordinador.async_leer_imagen(area)
    except ValueError as err:
        connection.send_error(msg["id"], "area_invalida", str(err))
        return
    connection.send_result(msg["id"], {"imagen": base64.b64encode(png).decode() if png else None})


async def async_setup_entry(hass: HomeAssistant, entry: CasaPlanoConfigEntry) -> bool:
    coordinator = CasaPlanoCoordinator(hass)
    await coordinator.async_cargar()
    entry.runtime_data = coordinator
    n = importar(hass, entry, coordinator)
    _LOGGER.info("Casa plano: %s subentradas nuevas para los dispositivos del plano", n)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_recargar))
    return True


def importar(hass: HomeAssistant, entry: ConfigEntry, coordinator: CasaPlanoCoordinator) -> int:
    """Crea una subentrada por cada dispositivo del plano que exista en HA y aún no la tenga."""
    reg = er.async_get(hass)
    ya = {s.unique_id for s in entry.subentries.values()}
    n = 0
    for entity_id, d in coordinator.data["dispositivos"].items():
        if entity_id in ya or hass.states.get(entity_id) is None and reg.async_get(entity_id) is None:
            continue
        ent = reg.async_get(entity_id)
        area = coordinator.data["areas"].get(d.get("area"), {})
        hass.config_entries.async_add_subentry(entry, ConfigSubentry(
            data=MappingProxyType({CONF_ENTITY_ID: entity_id, CONF_DEVICE_ID: ent.device_id if ent else None}),
            subentry_type=SUBENTRY_UBICACION,
            title=f"{d.get('nombre') or entity_id} ({area.get('nombre', d.get('area', '?'))})",
            unique_id=entity_id,
        ))
        n += 1
    return n


async def _recargar(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CasaPlanoConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
