"""Casa plano: ubicación de cada dispositivo en el plano del hub, editable desde HA.

Patrón de Battery Notes: una entrada principal y una subentrada por cada entidad colocada.
El plano (coordenadas, sala, icono) vive en el hub (pi-games-hub, /api/casa-plano); aquí
sólo se guarda qué entidad gestiona cada subentrada.
"""

from __future__ import annotations

import logging
from types import MappingProxyType

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_DEVICE_ID, CONF_ENTITY_ID, CONF_URL, DEFAULT_URL, OPT_IMPORTADO, SUBENTRY_UBICACION
from .coordinator import CasaPlanoCoordinator

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.IMAGE]

type CasaPlanoConfigEntry = ConfigEntry[CasaPlanoCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: CasaPlanoConfigEntry) -> bool:
    coordinator = CasaPlanoCoordinator(hass, entry.data.get(CONF_URL, DEFAULT_URL))
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    if not entry.options.get(OPT_IMPORTADO):
        n = importar(hass, entry, coordinator)
        _LOGGER.info("Casa plano: importadas %s ubicaciones del plano", n)
        hass.config_entries.async_update_entry(entry, options={**entry.options, OPT_IMPORTADO: True})

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_recargar))
    return True


def importar(hass: HomeAssistant, entry: ConfigEntry, coordinator: CasaPlanoCoordinator) -> int:
    """Crea una subentrada por cada entidad del plano que exista en HA y aún no esté."""
    reg = er.async_get(hass)
    ya = {s.unique_id for s in entry.subentries.values()}
    n = 0
    for entity_id, d in coordinator.data["dispositivos"].items():
        if entity_id in ya or hass.states.get(entity_id) is None and reg.async_get(entity_id) is None:
            continue
        ent = reg.async_get(entity_id)
        sala = coordinator.data["salas"].get(d.get("sala"), {})
        hass.config_entries.async_add_subentry(entry, ConfigSubentry(
            data=MappingProxyType({CONF_ENTITY_ID: entity_id, CONF_DEVICE_ID: ent.device_id if ent else None}),
            subentry_type=SUBENTRY_UBICACION,
            title=f"{d.get('nombre') or entity_id} ({sala.get('nombre', '?')})",
            unique_id=entity_id,
        ))
        n += 1
    return n


async def _recargar(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CasaPlanoConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
