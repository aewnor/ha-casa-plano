"""Sensor «Ubicación en plano» de cada subentrada, colgado del dispositivo de la entidad."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import CasaPlanoConfigEntry
from .const import CONF_ENTITY_ID, PLANTAS, SUBENTRY_UBICACION
from .coordinator import CasaPlanoCoordinator, casilla


async def async_setup_entry(hass: HomeAssistant, entry: CasaPlanoConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    for sub in entry.subentries.values():
        if sub.subentry_type != SUBENTRY_UBICACION:
            continue
        async_add_entities([UbicacionSensor(hass, entry.runtime_data, sub.data[CONF_ENTITY_ID], sub.subentry_id)],
                           config_subentry_id=sub.subentry_id)


class UbicacionSensor(CoordinatorEntity[CasaPlanoCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_icon = "mdi:floor-plan"
    _attr_translation_key = "ubicacion"

    def __init__(self, hass: HomeAssistant, coordinator: CasaPlanoCoordinator, entity_id: str, subentry_id: str) -> None:
        super().__init__(coordinator)
        self.origen = entity_id
        self._attr_unique_id = f"{subentry_id}_ubicacion"
        objeto = entity_id.split(".", 1)[1]
        self.entity_id = f"sensor.{objeto}_ubicacion_plano"
        ent = er.async_get(hass).async_get(entity_id)
        dev = dr.async_get(hass).async_get(ent.device_id) if ent and ent.device_id else None
        if dev:
            self.device_entry = dev
        else:
            st = hass.states.get(entity_id)
            self._attr_name = f"{(st.name if st else objeto)} ubicación en plano"
            self._attr_has_entity_name = False

    def _d(self) -> dict | None:
        return (self.coordinator.data or {}).get("dispositivos", {}).get(self.origen)

    @property
    def native_value(self) -> str:
        d = self._d()
        if not d:
            return "Sin colocar"
        s = self.coordinator.data["salas"].get(d.get("sala"))
        return s.get("nombre", d.get("sala")) if s else d.get("sala")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self._d()
        if not d:
            return {"entidad": self.origen}
        s = self.coordinator.data["salas"].get(d.get("sala"), {})
        return {
            "entidad": self.origen,
            "planta": PLANTAS.get(s.get("nivel"), s.get("nivel")),
            "sala": s.get("nombre"),
            "sala_id": d.get("sala"),
            "casilla": casilla(s, d["x"], d["z"]) if s else None,
            "x": d.get("x"),
            "z": d.get("z"),
            "altura": d.get("y"),
            "icono": d.get("icono") or "automático",
            "modelo": d.get("modelo"),
            "tipo": d.get("tipo"),
            "nombre_en_plano": d.get("nombre"),
            "id_plano": d.get("id"),
        }
