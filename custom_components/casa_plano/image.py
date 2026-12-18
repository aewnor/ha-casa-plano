"""Imagen «Mapa en plano»: la imagen del área con el dispositivo marcado."""

from __future__ import annotations

import hashlib
import json

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import CasaPlanoConfigEntry
from .const import CONF_ENTITY_ID, SUBENTRY_UBICACION
from .coordinator import CasaPlanoCoordinator
from .mapa import marcar


async def async_setup_entry(hass: HomeAssistant, entry: CasaPlanoConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    for sub in entry.subentries.values():
        if sub.subentry_type == SUBENTRY_UBICACION:
            async_add_entities([MapaImagen(hass, entry.runtime_data, sub.data[CONF_ENTITY_ID], sub.subentry_id)],
                               config_subentry_id=sub.subentry_id)


class MapaImagen(CoordinatorEntity[CasaPlanoCoordinator], ImageEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "mapa"
    _attr_content_type = "image/png"

    def __init__(self, hass: HomeAssistant, coordinator: CasaPlanoCoordinator, entity_id: str, subentry_id: str) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        ImageEntity.__init__(self, hass)
        self.origen = entity_id
        self._attr_unique_id = f"{subentry_id}_mapa"
        objeto = entity_id.split(".", 1)[1]
        self.entity_id = f"image.{objeto}_mapa_plano"
        ent = er.async_get(hass).async_get(entity_id)
        dev = dr.async_get(hass).async_get(ent.device_id) if ent and ent.device_id else None
        if dev:
            self.device_entry = dev
        else:
            st = hass.states.get(entity_id)
            self._attr_name = f"{(st.name if st else objeto)} mapa en plano"
            self._attr_has_entity_name = False
        self._huella: str | None = None
        self._png: bytes | None = None
        self._actualizar_huella()

    def _clave(self) -> str:
        data = self.coordinator.data or {}
        d = data.get("dispositivos", {}).get(self.origen)
        if not d:
            return ""
        # cambia si se mueve algo del área o cambia el área (imagen, nombre, tamaño)
        vecinos = [(x["entity_id"], x["u"], x["v"]) for x in data.get("lista", []) if x.get("area") == d.get("area")]
        return hashlib.sha1(json.dumps([d, vecinos, data["areas"].get(d.get("area"), {})], sort_keys=True,
                                       default=str).encode()).hexdigest()

    def _actualizar_huella(self) -> None:
        h = self._clave()
        if h != self._huella:
            self._huella = h
            self._png = None
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._actualizar_huella()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        return super().available and bool(self._huella)

    async def async_image(self) -> bytes | None:
        if self._png is None:
            d = (self.coordinator.data or {}).get("dispositivos", {}).get(self.origen)
            if not d:
                return None
            data = self.coordinator.data
            try:
                base = await self.coordinator.async_leer_imagen(d.get("area")) if d.get("area") else None
            except ValueError:  # área que ya no existe o no válida: se pinta sin planta
                base = None
            otros = [(x["u"], x["v"]) for x in data.get("lista", []) if x.get("area") == d.get("area") and x is not d]
            pie = d.get("nombre") or self.origen
            if d.get("y") is not None:
                pie += f" · {d['y']:g} m de alto"
            if d.get("orientacion") is not None:
                pie += f" · orientación {d['orientacion']}°"
            self._png = await self.hass.async_add_executor_job(
                marcar, base, d["u"], d["v"], d.get("orientacion"), d.get("nombre") or self.origen, otros, pie)
        return self._png
