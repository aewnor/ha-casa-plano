"""Config flow de Casa plano: una entrada y una subentrada «ubicación» por entidad colocada."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, ConfigSubentryFlow, SubentryFlowResult
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (DeviceSelector, DeviceSelectorConfig, NumberSelector,
                                            NumberSelectorConfig, NumberSelectorMode, SelectOptionDict,
                                            SelectSelector, SelectSelectorConfig, SelectSelectorMode,
                                            TextSelector)

from .const import CONF_DEVICE_ID, CONF_ENTITY_ID, DOMAIN, ICONOS, SUBENTRY_UBICACION, TIPOS

AUTO = "auto"
DOMINIOS = ["light", "switch", "camera", "media_player", "climate", "fan", "vacuum", "cover",
            "binary_sensor", "sensor", "lock", "remote"]


class CasaPlanoFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, _: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_UBICACION: UbicacionFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title="Casa plano", data={})


class UbicacionFlow(ConfigSubentryFlow):
    """Añadir o cambiar la posición de una entidad en la imagen de su área."""

    def __init__(self) -> None:
        self.datos: dict[str, Any] = {}

    def _coord(self):
        return self._get_entry().runtime_data

    def _opciones_areas(self) -> list[SelectOptionDict]:
        areas = sorted(self._coord().data["areas"].values(), key=lambda a: (-a.get("nivel", 0), a.get("nombre", "")))
        return [SelectOptionDict(value=a["id"], label=a.get("nombre", a["id"])) for a in areas]

    # --- alta -------------------------------------------------------------------------
    def _entidad_principal(self, device_id: str) -> str | None:
        """La entidad que representa al dispositivo en el plano: la de uso principal (no diagnóstico)."""
        ents = [e for e in er.async_entries_for_device(er.async_get(self.hass), device_id)
                if e.platform != DOMAIN and not e.hidden_by and not e.disabled_by]
        if not ents:
            return None
        ya = {s.unique_id for s in self._get_entry().subentries.values()}
        orden = lambda e: (bool(e.entity_category), e.entity_id in ya,  # noqa: E731
                           DOMINIOS.index(e.domain) if e.domain in DOMINIOS else 99, e.entity_id)
        return sorted(ents, key=orden)[0].entity_id

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        errors = {}
        if user_input is not None:
            e = self._entidad_principal(user_input[CONF_DEVICE_ID])
            if e is None:
                errors["base"] = "sin_entidades"
            elif any(s.unique_id == e for s in self._get_entry().subentries.values()):
                errors["base"] = "ya_existe"
            else:
                self.datos = {CONF_ENTITY_ID: e, "actual": self._coord().data["dispositivos"].get(e) or {}}
                return await self.async_step_area()
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema(
            {vol.Required(CONF_DEVICE_ID): DeviceSelector(DeviceSelectorConfig())}))

    # --- cambiar ------------------------------------------------------------------------
    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        sub = self._get_reconfigure_subentry()
        e = sub.data[CONF_ENTITY_ID]
        self.datos = {CONF_ENTITY_ID: e, "actual": self._coord().data["dispositivos"].get(e) or {}}
        return await self.async_step_area()

    async def async_step_area(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            self.datos["area"] = user_input["area"]
            return await self.async_step_posicion()
        actual = self.datos.get("actual") or {}
        defecto = actual.get("area") if actual.get("area") in self._coord().data["areas"] else vol.UNDEFINED
        return self.async_show_form(
            step_id="area",
            description_placeholders={"entidad": self.datos[CONF_ENTITY_ID]},
            data_schema=vol.Schema({vol.Required("area", default=defecto): SelectSelector(SelectSelectorConfig(
                options=self._opciones_areas(), mode=SelectSelectorMode.DROPDOWN))}))

    async def async_step_posicion(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        coord = self._coord()
        area = coord.data["areas"][self.datos["area"]]
        actual = self.datos.get("actual") or {}
        misma = actual.get("area") == area["id"]
        errors = {}
        if user_input is not None:
            u, v = user_input.get("u"), user_input.get("v")
            if u is None or v is None:
                errors["base"] = "faltan_posicion"
            else:
                cuerpo = {"entity_id": self.datos[CONF_ENTITY_ID], "area": area["id"],
                          "u": float(u) / 100, "v": float(v) / 100,
                          "y": user_input.get("altura"), "orientacion": user_input.get("orientacion"),
                          "icono": "" if user_input.get("icono") == AUTO else user_input.get("icono"),
                          "nombre": (user_input.get("nombre") or "").strip()}
                if user_input.get("tipo") and user_input["tipo"] != AUTO:
                    cuerpo["tipo"] = user_input["tipo"]
                try:
                    await coord.async_ubicar(cuerpo)
                except ValueError as err:
                    errors["base"] = "no_guardado"
                    self.datos["error"] = str(err)
                else:
                    n = cuerpo["nombre"] or actual.get("nombre") or self.datos[CONF_ENTITY_ID]
                    titulo = f"{n} ({area.get('nombre')})"
                    if self.source == "reconfigure":
                        return self.async_update_and_abort(self._get_entry(), self._get_reconfigure_subentry(), title=titulo)
                    ent = er.async_get(self.hass).async_get(self.datos[CONF_ENTITY_ID])
                    return self.async_create_entry(title=titulo, unique_id=self.datos[CONF_ENTITY_ID], data={
                        CONF_ENTITY_ID: self.datos[CONF_ENTITY_ID], CONF_DEVICE_ID: ent.device_id if ent else None})
        num = lambda mn, mx, paso=0.05, unidad=None: NumberSelector(NumberSelectorConfig(  # noqa: E731
            min=mn, max=mx, step=paso, mode=NumberSelectorMode.BOX, unit_of_measurement=unidad))

        def def_(k, v):
            return vol.Optional(k, description={"suggested_value": v}) if v is not None else vol.Optional(k)

        iconos = [SelectOptionDict(value=AUTO, label="Automático (según la entidad)")] + [SelectOptionDict(value=i, label=i) for i in ICONOS]
        tipos = [SelectOptionDict(value=AUTO, label="Sin cambiar")] + [SelectOptionDict(value=t, label=t) for t in TIPOS]
        schema = vol.Schema({
            def_("u", round(actual["u"] * 100, 1) if misma and "u" in actual else None): num(0, 100, 0.1, "%"),
            def_("v", round(actual["v"] * 100, 1) if misma and "v" in actual else None): num(0, 100, 0.1, "%"),
            def_("altura", actual.get("y", 1.2)): num(0, 10, 0.05, "m"),
            def_("orientacion", actual.get("orientacion")): num(0, 359, 5, "°"),
            vol.Optional("icono", default=actual.get("icono") or AUTO): SelectSelector(SelectSelectorConfig(options=iconos, mode=SelectSelectorMode.DROPDOWN)),
            vol.Optional("tipo", default=AUTO): SelectSelector(SelectSelectorConfig(options=tipos, mode=SelectSelectorMode.DROPDOWN)),
            def_("nombre", actual.get("nombre")): TextSelector(),
        })
        return self.async_show_form(step_id="posicion", data_schema=schema, errors=errors, description_placeholders={
            "area": area.get("nombre", area["id"]), "error": self.datos.get("error", ""),
            "mapa": self._mapa_md(misma)})

    def _mapa_md(self, misma: bool) -> str:
        """Mapa actual del dispositivo (si ya está colocado) y enlace al panel para colocarlo tocando la imagen."""
        e = self.datos[CONF_ENTITY_ID]
        ent = er.async_get(self.hass).async_get(e)
        enlace = f"/casa-plano?dispositivo={ent.device_id}" if ent and ent.device_id else "/casa-plano"
        md = f"**Más fácil: [colócalo tocando sobre la imagen en el panel Casa plano]({enlace}).**\n\n"
        st = self.hass.states.get(f"image.{e.split('.', 1)[1]}_mapa_plano")
        if misma and st and st.attributes.get("entity_picture"):
            md += f"Posición actual:\n\n![Mapa]({st.attributes['entity_picture']})\n\n"
        return md
