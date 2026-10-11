"""Config flow de Casa plano: entrada principal + subentradas «ubicación» por entidad."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import (ConfigEntry, ConfigFlow, ConfigFlowResult, ConfigSubentryFlow,
                                          OptionsFlow, SubentryFlowResult)
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (EntitySelector, EntitySelectorConfig, NumberSelector,
                                            NumberSelectorConfig, NumberSelectorMode, SelectOptionDict,
                                            SelectSelector, SelectSelectorConfig, SelectSelectorMode,
                                            TextSelector)

from .const import (CASILLA, CONF_DEVICE_ID, CONF_ENTITY_ID, CONF_URL, DEFAULT_URL, DOMAIN, ICONOS,
                    OPT_IMPORTADO, SUBENTRY_UBICACION, TIPOS)
from .coordinator import casilla, desde_casilla, etiqueta_sala

AUTO = "auto"


class CasaPlanoFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, _: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_UBICACION: UbicacionFlow}

    @staticmethod
    @callback
    def async_get_options_flow(_: ConfigEntry) -> OptionsFlow:
        return CasaPlanoOptions()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors = {}
        if user_input is not None:
            url = user_input[CONF_URL].rstrip("/")
            try:
                async with async_get_clientsession(self.hass).get(url + "/api/casa-plano/plano",
                                                                   timeout=aiohttp.ClientTimeout(total=10)) as r:
                    if r.status != 200:
                        raise ValueError
            except (aiohttp.ClientError, TimeoutError, ValueError):
                errors["base"] = "sin_hub"
            else:
                return self.async_create_entry(title="Casa plano", data={CONF_URL: url})
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema(
            {vol.Required(CONF_URL, default=DEFAULT_URL): TextSelector()}))


class CasaPlanoOptions(OptionsFlow):
    """Permite volver a importar del plano las entidades que aún no tengan subentrada."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            opts = dict(self.config_entry.options)
            if user_input.get("reimportar"):
                opts[OPT_IMPORTADO] = False
            return self.async_create_entry(data=opts)
        return self.async_show_form(step_id="init", data_schema=vol.Schema(
            {vol.Optional("reimportar", default=False): bool}))


class UbicacionFlow(ConfigSubentryFlow):
    """Añadir o cambiar la ubicación de una entidad en el plano."""

    def __init__(self) -> None:
        self.datos: dict[str, Any] = {}

    def _coord(self):
        return self._get_entry().runtime_data

    def _opciones_salas(self) -> list[SelectOptionDict]:
        salas = sorted(self._coord().data["salas"].values(), key=lambda s: (-s.get("nivel", 0), s.get("nombre", "")))
        return [SelectOptionDict(value=s["id"], label=etiqueta_sala(s)) for s in salas]

    # --- alta -------------------------------------------------------------------------
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        errors = {}
        if user_input is not None:
            e = user_input[CONF_ENTITY_ID]
            if any(s.unique_id == e for s in self._get_entry().subentries.values()):
                errors["base"] = "ya_existe"
            else:
                self.datos = {CONF_ENTITY_ID: e}
                actual = self._coord().data["dispositivos"].get(e) or {}
                self.datos["actual"] = actual
                return await self.async_step_sala()
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema(
            {vol.Required(CONF_ENTITY_ID): EntitySelector(EntitySelectorConfig())}))

    # --- cambiar ------------------------------------------------------------------------
    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        sub = self._get_reconfigure_subentry()
        e = sub.data[CONF_ENTITY_ID]
        self.datos = {CONF_ENTITY_ID: e, "actual": self._coord().data["dispositivos"].get(e) or {}}
        return await self.async_step_sala()

    async def async_step_sala(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            self.datos["sala"] = user_input["sala"]
            return await self.async_step_posicion()
        actual = self.datos.get("actual") or {}
        defecto = actual.get("sala") if actual.get("sala") in self._coord().data["salas"] else vol.UNDEFINED
        return self.async_show_form(
            step_id="sala",
            description_placeholders={"entidad": self.datos[CONF_ENTITY_ID]},
            data_schema=vol.Schema({vol.Required("sala", default=defecto): SelectSelector(SelectSelectorConfig(
                options=self._opciones_salas(), mode=SelectSelectorMode.DROPDOWN))}))

    async def async_step_posicion(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        coord = self._coord()
        s = coord.data["salas"][self.datos["sala"]]
        actual = self.datos.get("actual") or {}
        misma = actual.get("sala") == s["id"]
        errors = {}
        if user_input is not None:
            x, z = user_input.get("x"), user_input.get("z")
            if (c := (user_input.get("casilla") or "").strip()):
                pos = desde_casilla(s, c)
                if pos is None:
                    errors["casilla"] = "casilla_mala"
                else:
                    x, z = pos
            if not errors and (x is None or z is None):
                errors["base"] = "faltan_coordenadas"
            if not errors:
                cuerpo = {"entity_id": self.datos[CONF_ENTITY_ID], "sala": s["id"], "x": x, "z": z,
                          "y": user_input.get("altura"),
                          "icono": "" if user_input.get("icono") == AUTO else user_input.get("icono"),
                          "modelo": "" if user_input.get("modelo") == AUTO else user_input.get("modelo")}
                if (n := (user_input.get("nombre") or "").strip()):
                    cuerpo["nombre"] = n
                if user_input.get("tipo") and user_input["tipo"] != AUTO:
                    cuerpo["tipo"] = user_input["tipo"]
                try:
                    await coord.async_ubicar(cuerpo)
                except (ValueError, aiohttp.ClientError, TimeoutError) as err:
                    errors["base"] = "hub"
                    self.datos["error"] = str(err)
                else:
                    titulo = f"{n or actual.get('nombre') or self.datos[CONF_ENTITY_ID]} ({s.get('nombre')})"
                    if self.source == "reconfigure":
                        return self.async_update_and_abort(self._get_entry(), self._get_reconfigure_subentry(), title=titulo)
                    ent = er.async_get(self.hass).async_get(self.datos[CONF_ENTITY_ID])
                    return self.async_create_entry(title=titulo, unique_id=self.datos[CONF_ENTITY_ID], data={
                        CONF_ENTITY_ID: self.datos[CONF_ENTITY_ID], CONF_DEVICE_ID: ent.device_id if ent else None})
        num = lambda mn, mx: NumberSelector(NumberSelectorConfig(min=mn, max=mx, step=0.05, mode=NumberSelectorMode.BOX, unit_of_measurement="m"))
        def def_(k, v):
            return vol.Optional(k, description={"suggested_value": v}) if v is not None else vol.Optional(k)
        iconos = [SelectOptionDict(value=AUTO, label="Automático (según la entidad)")] + [SelectOptionDict(value=i, label=i) for i in ICONOS]
        modelos = [SelectOptionDict(value=AUTO, label="Ninguno")] + [SelectOptionDict(value=m, label=nombre) for m, nombre in coord.data["modelos"]]
        tipos = [SelectOptionDict(value=AUTO, label="Sin cambiar")] + [SelectOptionDict(value=t, label=t) for t in TIPOS]
        ncol = int(s["ancho"] / CASILLA + 0.999); nfil = int(s["fondo"] / CASILLA + 0.999)
        letras = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        ultima = letras[ncol - 1] if ncol <= 26 else "A" + letras[ncol - 27]
        schema = vol.Schema({
            def_("casilla", casilla(s, actual["x"], actual["z"]) if misma else None): TextSelector(),
            def_("x", actual.get("x") if misma else None): num(s["x"], s["x"] + s["ancho"]),
            def_("z", actual.get("z") if misma else None): num(s["z"], s["z"] + s["fondo"]),
            def_("altura", actual.get("y", 1.0)): NumberSelector(NumberSelectorConfig(min=0, max=12, step=0.05, mode=NumberSelectorMode.BOX, unit_of_measurement="m")),
            vol.Optional("icono", default=actual.get("icono") or AUTO): SelectSelector(SelectSelectorConfig(options=iconos, mode=SelectSelectorMode.DROPDOWN)),
            vol.Optional("modelo", default=actual.get("modelo") or AUTO): SelectSelector(SelectSelectorConfig(options=modelos, mode=SelectSelectorMode.DROPDOWN)),
            vol.Optional("tipo", default=AUTO): SelectSelector(SelectSelectorConfig(options=tipos, mode=SelectSelectorMode.DROPDOWN)),
            def_("nombre", actual.get("nombre")): TextSelector(),
        })
        return self.async_show_form(step_id="posicion", data_schema=schema, errors=errors, description_placeholders={
            "sala": etiqueta_sala(s), "x0": f"{s['x']:g}", "x1": f"{s['x'] + s['ancho']:g}",
            "z0": f"{s['z']:g}", "z1": f"{s['z'] + s['fondo']:g}", "ultima": f"{ultima}{nfil}",
            "error": self.datos.get("error", "")})
