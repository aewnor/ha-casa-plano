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


def marcar(base: bytes | None, u: float, v: float, orientacion: float | None, etiqueta: str,
           otros: list[tuple[float, float]] = (), pie: str = "") -> bytes:
    """PNG del área con el dispositivo en (u, v), los demás del área en gris y un pie de texto.

    Sin imagen, una hoja en blanco con aviso.
    """
    if base:
        im = Image.open(io.BytesIO(base)).convert("RGB")
    else:
        im = Image.new("RGB", (900, 600), (250, 250, 247))
        ImageDraw.Draw(im).text((450, 300), "Sin imagen de plano", fill=(90, 90, 90), font=_fuente(28), anchor="mm")
    ancho, alto = im.size
    dr = ImageDraw.Draw(im, "RGBA")
    lado = max(ancho, alto)
    for ou, ov in otros:
        r = max(4, lado // 220)
        dr.ellipse([ou * ancho - r, ov * alto - r, ou * ancho + r, ov * alto + r], fill=(120, 120, 120), outline=(255, 255, 255))
    x, y = u * ancho, v * alto
    radio = max(10, lado // 70)
    rojo = (220, 30, 30)
    if orientacion is not None:
        a = math.radians(orientacion)
        largo = radio * 3.5
        fin = (x + math.sin(a) * largo, y - math.cos(a) * largo)  # 0 = arriba de la imagen, 90 = derecha
        dr.line([(x, y), fin], fill=rojo, width=max(3, radio // 3))
    dr.ellipse([x - radio * 1.8, y - radio * 1.8, x + radio * 1.8, y + radio * 1.8], fill=(220, 30, 30, 50))
    dr.ellipse([x - radio, y - radio, x + radio, y + radio], outline=rojo, width=max(3, radio // 4), fill=(255, 255, 255))
    dr.ellipse([x - radio / 2, y - radio / 2, x + radio / 2, y + radio / 2], fill=rojo)
    fuente = _fuente(max(14, lado // 55))
    if etiqueta:
        # a la derecha del punto, o a la izquierda si no cabe
        caja = dr.textbbox((0, 0), etiqueta, font=fuente)
        w, h = caja[2] - caja[0], caja[3] - caja[1]
        tx = x + radio * 2 if x + radio * 2 + w + 8 < ancho else x - radio * 2 - w
        ty = min(max(4, y - h / 2), alto - h - 8)
        dr.rounded_rectangle([tx - 5, ty - 4, tx + w + 5, ty + h + 8], radius=5, fill=(255, 255, 255, 225), outline=rojo)
        dr.text((tx, ty), etiqueta, fill=(160, 0, 0), font=fuente)
    if pie:  # abajo a la izquierda (el título del área va abajo a la derecha)
        caja = dr.textbbox((12, alto - 10), pie, font=fuente, anchor="ld")
        dr.rounded_rectangle([caja[0] - 6, caja[1] - 5, caja[2] + 6, caja[3] + 5], radius=5, fill=(255, 255, 255, 225))
        dr.text((12, alto - 10), pie, fill=(20, 20, 20), font=fuente, anchor="ld")
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
