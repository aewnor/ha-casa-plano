"""Plano de la casa en HA: áreas (una imagen de planta cada una) y dispositivos (posición en esa imagen)."""

from __future__ import annotations

import copy
import logging
import os
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import CARPETA_IMAGENES, DOMAIN, STORAGE_KEY, STORAGE_VERSION
from .mapa import PNG_CABECERA, tamano_png

_LOGGER = logging.getLogger(__name__)
RE_AREA = re.compile(r"[a-z0-9_]{1,40}")
CAMPOS_DISPOSITIVO = ("entity_id", "area", "y", "orientacion", "nombre", "icono", "modelo", "tipo")


def vacio() -> dict[str, Any]:
    return {"version": 1, "areas": {}, "dispositivos": []}


def indexar(datos: dict[str, Any]) -> dict[str, Any]:
    """Datos para las entidades: áreas, lista de dispositivos y el índice por entity_id."""
    por_entidad: dict[str, dict] = {}
    for d in datos["dispositivos"]:
        por_entidad.setdefault(d["entity_id"], d)
    return {"areas": datos["areas"], "lista": datos["dispositivos"], "dispositivos": por_entidad}


def validar_area(area: Any) -> str:
    if not isinstance(area, str) or not RE_AREA.fullmatch(area):
        raise ValueError("el área solo puede tener minúsculas, números y _ (hasta 40 caracteres)")
    return area


def validar_posicion(u: Any, v: Any) -> tuple[float, float]:
    try:
        u, v = float(u), float(v)
    except (TypeError, ValueError) as err:
        raise ValueError("la posición tiene que ser un número") from err
    if not (0 <= u <= 1 and 0 <= v <= 1):
        raise ValueError("la posición tiene que estar dentro de la imagen del área")
    return u, v


class CasaPlanoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Áreas y dispositivos guardados en HA. Se actualiza al cambiar algo; no sondea nada."""

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN)
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._datos: dict[str, Any] = vacio()
        self._carpeta = hass.config.path(CARPETA_IMAGENES)

    async def async_cargar(self) -> None:
        guardado = await self._store.async_load()
        if guardado:
            self._datos = guardado
        self.data = indexar(self._datos)

    def _ruta(self, area: str) -> str:
        return os.path.join(self._carpeta, f"{area}.png")

    def _escribir_imagen(self, area: str, png: bytes) -> None:
        os.makedirs(self._carpeta, exist_ok=True)
        tmp = self._ruta(area) + ".tmp"
        with open(tmp, "wb") as f:
            f.write(png)
        os.replace(tmp, self._ruta(area))

    def _leer_imagen(self, area: str) -> bytes | None:
        try:
            with open(self._ruta(area), "rb") as f:
                return f.read()
        except OSError:
            return None

    async def async_leer_imagen(self, area: str) -> bytes | None:
        return await self.hass.async_add_executor_job(self._leer_imagen, area)

    async def _guardar(self, datos: dict[str, Any]) -> None:
        self._datos = datos
        await self._store.async_save(datos)
        self.async_set_updated_data(indexar(datos))

    async def async_subir_area(self, area: str, nombre: str | None, nivel: int, png: bytes,
                               escala_m: float | None = None) -> None:
        """Sube (o sustituye) la imagen de planta de un área. Las posiciones de sus dispositivos se conservan."""
        validar_area(area)
        if not png.startswith(PNG_CABECERA):
            raise ValueError("la imagen tiene que ser PNG")
        ancho, alto = tamano_png(png)
        await self.hass.async_add_executor_job(self._escribir_imagen, area, png)
        datos = copy.deepcopy(self._datos)
        meta = {"id": area, "nombre": nombre or area, "nivel": int(nivel), "imagen": f"{area}.png",
                "ancho_px": ancho, "alto_px": alto}
        if escala_m:
            meta["escala_m"] = float(escala_m)
        datos["areas"][area] = meta
        await self._guardar(datos)

    async def async_subir_datos(self, areas: list[dict[str, Any]], dispositivos: list[dict[str, Any]]) -> None:
        """Sustituye áreas y dispositivos enteros (lo usa el hub al generar las imágenes)."""
        datos = vacio()
        for a in areas:
            area = validar_area(a["id"])
            if a.get("imagen") is not None:
                if not a["imagen"].startswith(PNG_CABECERA):
                    raise ValueError(f"la imagen de {area} tiene que ser PNG")
                ancho, alto = tamano_png(a["imagen"])
                await self.hass.async_add_executor_job(self._escribir_imagen, area, a["imagen"])
            else:
                ancho, alto = self._datos["areas"].get(area, {}).get("ancho_px"), self._datos["areas"].get(area, {}).get("alto_px")
            meta = {"id": area, "nombre": a.get("nombre") or area, "nivel": int(a.get("nivel", 0)),
                    "imagen": f"{area}.png", "ancho_px": ancho, "alto_px": alto}
            if a.get("escala_m"):
                meta["escala_m"] = float(a["escala_m"])
            datos["areas"][area] = meta
        for d in dispositivos:
            if not isinstance(d, dict) or not d.get("entity_id"):
                raise ValueError("cada dispositivo necesita «entity_id»")
            if d["entity_id"] in {x["entity_id"] for x in datos["dispositivos"]}:
                continue
            if d.get("area") not in datos["areas"]:
                raise ValueError(f"el dispositivo {d['entity_id']} apunta a un área que no existe")
            u, v = validar_posicion(d.get("u"), d.get("v"))
            limpio = {k: d[k] for k in CAMPOS_DISPOSITIVO if d.get(k) is not None}
            limpio.update(id=d.get("id") or _id_nuevo(d["entity_id"], datos["dispositivos"]), u=round(u, 4), v=round(v, 4))
            datos["dispositivos"].append(limpio)
        await self._guardar(datos)

    async def async_ubicar(self, cuerpo: dict[str, Any]) -> bool:
        """Crea, mueve o quita un dispositivo. Devuelve True si es nuevo. Lanza ValueError si no cabe."""
        datos = copy.deepcopy(self._datos)
        entidad = cuerpo["entity_id"]
        dev = next((d for d in datos["dispositivos"] if d["entity_id"] == entidad), None)
        if cuerpo.get("quitar"):
            if dev is not None:
                datos["dispositivos"].remove(dev)
            await self._guardar(datos)
            return False
        area = validar_area(cuerpo.get("area"))
        if area not in datos["areas"]:
            raise ValueError("área desconocida")
        u, v = validar_posicion(cuerpo.get("u"), cuerpo.get("v"))
        nuevo = dev is None
        if nuevo:
            dev = {"id": _id_nuevo(entidad, datos["dispositivos"]), "entity_id": entidad, "y": 1.2}
            datos["dispositivos"].append(dev)
        dev.update(area=area, u=round(u, 4), v=round(v, 4))
        if cuerpo.get("y") is not None:
            dev["y"] = round(min(10.0, max(0.0, float(cuerpo["y"]))), 2)
        if "orientacion" in cuerpo:
            if cuerpo["orientacion"] is None:
                dev.pop("orientacion", None)
            else:
                dev["orientacion"] = round(float(cuerpo["orientacion"])) % 360
        for campo in ("nombre", "icono", "modelo", "tipo"):
            if campo in cuerpo:
                if cuerpo[campo]:
                    dev[campo] = cuerpo[campo]
                else:
                    dev.pop(campo, None)
        await self._guardar(datos)
        return nuevo


def _id_nuevo(entidad: str, existentes: list[dict[str, Any]]) -> str:
    base = "d_ha_" + "".join(c if c.isalnum() else "_" for c in entidad)[:40]
    id_, n = base, 2
    ids = {d["id"] for d in existentes}
    while id_ in ids:
        id_ = f"{base}_{n}"
        n += 1
    return id_
