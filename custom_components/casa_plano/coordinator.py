"""Lee el plano del hub y lo indexa por entity_id."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CASILLA, DOMAIN, INTERVALO, LETRAS, PLANTAS

_LOGGER = logging.getLogger(__name__)


def casilla(sala: dict, x: float, z: float) -> str:
    """Casilla de 50 cm relativa a la esquina de la sala (A1 = x mínima, z mínima)."""
    col = int(max(0, x - sala["x"]) // CASILLA)
    fila = int(max(0, z - sala["z"]) // CASILLA) + 1
    letra = LETRAS[col] if col < len(LETRAS) else "A" + LETRAS[col - len(LETRAS)]
    return f"{letra}{fila}"


def desde_casilla(sala: dict, texto: str) -> tuple[float, float] | None:
    """'C4' → centro de la casilla en coordenadas del plano; None si no se entiende."""
    t = texto.strip().upper().replace(" ", "")
    letras = "".join(c for c in t if c.isalpha())
    num = "".join(c for c in t if c.isdigit())
    if not letras or not num or len(letras) > 2 or any(c not in LETRAS for c in letras):
        return None
    col = LETRAS.index(letras[-1]) + (len(LETRAS) if len(letras) == 2 else 0)
    fila = int(num)
    if fila < 1:
        return None
    return (round(sala["x"] + (col + 0.5) * CASILLA, 2), round(sala["z"] + (fila - 0.5) * CASILLA, 2))


def etiqueta_sala(s: dict) -> str:
    return f"{PLANTAS.get(s.get('nivel'), 'Planta ' + str(s.get('nivel')))} · {s.get('nombre') or s['id']}"


class CasaPlanoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Plano completo + índices."""

    def __init__(self, hass: HomeAssistant, url: str) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=INTERVALO))
        self.url = url.rstrip("/")
        self.session = async_get_clientsession(hass)

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            async with self.session.get(self.url + "/api/casa-plano/plano", timeout=aiohttp.ClientTimeout(total=15)) as r:
                if r.status != 200:
                    raise UpdateFailed(f"el hub respondió {r.status}")
                plano = await r.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(f"no se pudo leer el plano: {err}") from err
        salas = {s["id"]: s for s in plano.get("salas", []) if s.get("id") != "calle"}
        por_entidad: dict[str, dict] = {}
        for d in plano.get("dispositivos", []):
            e = d.get("entity_id")
            if e and e not in por_entidad:
                por_entidad[e] = d
        return {"plano": plano, "salas": salas, "dispositivos": por_entidad,
                "modelos": [(m["id"], m.get("nombre") or m["id"]) for m in plano.get("modelos", [])]}

    async def async_ubicar(self, cuerpo: dict) -> dict:
        """POST /api/casa-plano/ubicacion. Devuelve el JSON o lanza ValueError con el mensaje del hub."""
        async with self.session.post(self.url + "/api/casa-plano/ubicacion", json=cuerpo,
                                     timeout=aiohttp.ClientTimeout(total=15)) as r:
            datos = await r.json(content_type=None)
            if r.status != 200:
                raise ValueError(datos.get("error") or f"HTTP {r.status}")
        await self.async_request_refresh()
        return datos
