"""Plano de un área con la posición del dispositivo marcada (PNG, Pillow).

La imagen del área la sube el hub (o cualquier instalación) y las posiciones van en
porcentaje de esa imagen: u = 0 es el borde izquierdo, v = 0 el superior. La orientación
se cuenta en grados en sentido horario desde la parte alta de la imagen (0 = arriba).
"""

from __future__ import annotations

import io
import math
import os

from PIL import Image, ImageDraw, ImageFont

FUENTE = os.path.join(os.path.dirname(__file__), "DejaVuSans.ttf")  # con ñ y acentos
PNG_CABECERA = b"\x89PNG\r\n\x1a\n"


def tamano_png(datos: bytes) -> tuple[int, int]:
    """Ancho y alto de un PNG; ValueError si no lo es."""
    if not datos.startswith(PNG_CABECERA):
        raise ValueError("la imagen tiene que ser PNG")
    try:
        with Image.open(io.BytesIO(datos)) as im:
            return im.size
    except OSError as err:
        raise ValueError("PNG no válido") from err


def _fuente(tamano: int):
    try:
        return ImageFont.truetype(FUENTE, tamano)
    except OSError:
        return ImageFont.load_default(size=tamano)


def marcar(base: bytes | None, u: float, v: float, orientacion: float | None, etiqueta: str) -> bytes:
    """Devuelve el PNG del área con un punto en (u, v); sin imagen, una hoja en blanco con aviso."""
    if base:
        im = Image.open(io.BytesIO(base)).convert("RGB")
    else:
        im = Image.new("RGB", (900, 600), (250, 250, 247))
        ImageDraw.Draw(im).text((450, 300), "Sin imagen de plano", fill=(90, 90, 90), font=_fuente(28), anchor="mm")
    ancho, alto = im.size
    dr = ImageDraw.Draw(im)
    x, y = u * ancho, v * alto
    radio = max(10, ancho // 60)
    rojo = (220, 30, 30)
    if orientacion is not None:
        a = math.radians(orientacion)
        largo = radio * 3.5
        fin = (x + math.sin(a) * largo, y - math.cos(a) * largo)  # 0 = arriba de la imagen, 90 = derecha
        dr.line([(x, y), fin], fill=rojo, width=max(3, radio // 3))
    dr.ellipse([x - radio, y - radio, x + radio, y + radio], outline=rojo, width=3, fill=(255, 255, 255))
    dr.ellipse([x - radio / 2, y - radio / 2, x + radio / 2, y + radio / 2], fill=rojo)
    if etiqueta:
        dr.text((x + radio + 6, y - radio), etiqueta, fill=(160, 0, 0), font=_fuente(max(12, ancho // 70)))
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
