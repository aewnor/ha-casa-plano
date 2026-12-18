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


def validar_marco(marco: Any) -> list[float] | None:
    """Marco de la imagen en metros [x0, z0, x1, z1] (opcional): sirve para recolocar al cambiarla."""
    if marco is None:
        return None
    try:
        x0, z0, x1, z1 = (float(c) for c in marco)
    except (TypeError, ValueError) as err:
        raise ValueError("el marco tiene que ser [x0, z0, x1, z1] en metros") from err
    if x1 <= x0 or z1 <= z0:
        raise ValueError("el marco tiene que tener ancho y fondo")
    return [x0, z0, x1, z1]


def reproyectar(dispositivos: list[dict[str, Any]], area: str, viejo: list[float], nuevo: list[float]) -> int:
    """Pasa u y v de los dispositivos del área del marco viejo al nuevo (mismo sitio en metros)."""
    n = 0
    for d in dispositivos:
        if d.get("area") != area:
            continue
        x = viejo[0] + d["u"] * (viejo[2] - viejo[0])
        z = viejo[1] + d["v"] * (viejo[3] - viejo[1])
        d["u"] = round(min(1.0, max(0.0, (x - nuevo[0]) / (nuevo[2] - nuevo[0]))), 4)
        d["v"] = round(min(1.0, max(0.0, (z - nuevo[1]) / (nuevo[3] - nuevo[1]))), 4)
        n += 1
    return n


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
        """Ruta de la imagen del área, siempre dentro de la carpeta de imágenes.

        El área se valida (minúsculas, números y _) y, además, la ruta resuelta tiene que quedar
        dentro de la carpeta: ni «../» ni rutas absolutas pueden salir de ella.
        """
        validar_area(area)
        carpeta = os.path.realpath(self._carpeta)
        ruta = os.path.realpath(os.path.join(carpeta, f"{area}.png"))
        if os.path.dirname(ruta) != carpeta:
            raise ValueError("la imagen del área tiene que estar en la carpeta de Casa plano")
        return ruta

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
        """Imagen de un área guardada. Lanza ValueError si el área no es válida o no existe."""
        validar_area(area)
        if area not in self._datos["areas"]:
            raise ValueError("área desconocida")
        return await self.hass.async_add_executor_job(self._leer_imagen, area)

    async def _guardar(self, datos: dict[str, Any]) -> None:
        self._datos = datos
        await self._store.async_save(datos)
        self.async_set_updated_data(indexar(datos))

    async def async_subir_area(self, area: str, nombre: str | None, nivel: int, png: bytes,
                               escala_m: float | None = None, marco_m: Any = None,
                               marco_anterior_m: Any = None) -> int:
        """Sube (o sustituye) la imagen de planta de un área.

        Sin marcos, las posiciones (u, v) de sus dispositivos se conservan tal cual. Con marco_m
        (y el guardado o marco_anterior_m de la imagen anterior), se recalculan para que cada
        dispositivo siga en el mismo sitio en metros. Devuelve cuántos se han recolocado.
        """
        validar_area(area)
        nuevo, anterior = validar_marco(marco_m), validar_marco(marco_anterior_m)
        if not png.startswith(PNG_CABECERA):
            raise ValueError("la imagen tiene que ser PNG")
        ancho, alto = tamano_png(png)
        await self.hass.async_add_executor_job(self._escribir_imagen, area, png)
        datos = copy.deepcopy(self._datos)
        previo = datos["areas"].get(area, {})
        meta = {"id": area, "nombre": nombre or area, "nivel": int(nivel), "imagen": f"{area}.png",
                "ancho_px": ancho, "alto_px": alto}
        if escala_m:
            meta["escala_m"] = float(escala_m)
        n = 0
        if nuevo:
            meta["marco_m"] = nuevo
            viejo = previo.get("marco_m") or anterior
            if viejo and viejo != nuevo:
                n = reproyectar(datos["dispositivos"], area, viejo, nuevo)
        datos["areas"][area] = meta
        await self._guardar(datos)
        return n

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
            if marco := validar_marco(a.get("marco_m")):
                meta["marco_m"] = marco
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
