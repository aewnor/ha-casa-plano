"""Config flow de Casa plano: una entrada y una subentrada «ubicación» por entidad colocada."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, ConfigSubentryFlow, SubentryFlowResult
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import DeviceSelector, DeviceSelectorConfig

from .const import CONF_DEVICE_ID, DOMAIN, SUBENTRY_UBICACION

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
    """Elegir un dispositivo y llevarlo al panel, donde se coloca tocando sobre la imagen del área."""

    def _enlace(self, device_id: str) -> str:
        return f"/casa-plano?dispositivo={device_id}"

    def _entidad_principal(self, device_id: str) -> str | None:
        """La entidad que representa al dispositivo en el plano: la de uso principal (no diagnóstico)."""
        ents = [e for e in er.async_entries_for_device(er.async_get(self.hass), device_id)
                if e.platform != DOMAIN and not e.hidden_by and not e.disabled_by]
        if not ents:
            return None
        orden = lambda e: (bool(e.entity_category),  # noqa: E731
                           DOMINIOS.index(e.domain) if e.domain in DOMINIOS else 99, e.entity_id)
        return sorted(ents, key=orden)[0].entity_id

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        errors = {}
        if user_input is not None:
            if self._entidad_principal(user_input[CONF_DEVICE_ID]) is None:
                errors["base"] = "sin_entidades"
            else:
                return self.async_abort(reason="abrir_panel", description_placeholders={
                    "enlace": self._enlace(user_input[CONF_DEVICE_ID])})
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema(
            {vol.Required(CONF_DEVICE_ID): DeviceSelector(DeviceSelectorConfig())}))

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        sub = self._get_reconfigure_subentry()
        return self.async_abort(reason="abrir_panel", description_placeholders={
            "enlace": self._enlace(sub.data.get(CONF_DEVICE_ID) or "")})
