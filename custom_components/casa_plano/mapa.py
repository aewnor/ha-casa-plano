"""Dibuja la planta del dispositivo con su sala resaltada y el punto marcado (PNG, Pillow)."""

from __future__ import annotations

import io
import os

from PIL import Image, ImageDraw, ImageFont

from .const import CASILLA, LETRAS, PLANTAS
from .coordinator import casilla

ANCHO = 900
M = 34


FUENTE = os.path.join(os.path.dirname(__file__), "DejaVuSans.ttf")  # con ñ y acentos
MARGEN = 3.0  # metros de planta que se ven alrededor de la sala


def _fuente(t: int):
    try:
        return ImageFont.truetype(FUENTE, t)
    except OSError:
        return ImageFont.load_default(size=t)


def dibujar(plano: dict, salas: dict, entity_id: str) -> bytes | None:
    disp = next((d for d in plano.get("dispositivos", []) if d.get("entity_id") == entity_id), None)
    if not disp or disp.get("sala") not in salas:
        return None
    sala = salas[disp["sala"]]
    nivel = sala.get("nivel")
    todas = [s for s in salas.values() if s.get("nivel") == nivel]
    # ventana: la sala y MARGEN metros alrededor, sin salirse de la planta
    px0 = min(s["x"] for s in todas); px1 = max(s["x"] + s["ancho"] for s in todas)
    pz0 = min(s["z"] for s in todas); pz1 = max(s["z"] + s["fondo"] for s in todas)
    x0 = max(px0, sala["x"] - MARGEN); x1 = min(px1, sala["x"] + sala["ancho"] + MARGEN)
    z0 = max(pz0, sala["z"] - MARGEN); z1 = min(pz1, sala["z"] + sala["fondo"] + MARGEN)
    planta = [s for s in todas if s["x"] < x1 and s["x"] + s["ancho"] > x0 and s["z"] < z1 and s["z"] + s["fondo"] > z0]
    px = (ANCHO - 2 * M) / max(x1 - x0, 1)
    alto = int((z1 - z0) * px) + 2 * M + 40
    im = Image.new("RGB", (ANCHO, alto), (250, 250, 247))
    dr = ImageDraw.Draw(im)
    P = lambda x, z: (M + (x - x0) * px, M + 30 + (z - z0) * px)  # noqa: E731
    f_t, f_s, f_c = _fuente(18), _fuente(12), _fuente(10)

    def caja(s):
        return (max(s["x"], x0), max(s["z"], z0), min(s["x"] + s["ancho"], x1), min(s["z"] + s["fondo"], z1))

    for s in planta:
        es = s["id"] == sala["id"]
        a, b, c, e = caja(s)
        dr.rectangle([P(a, b), P(c, e)],
                     fill=(255, 236, 200) if es else (232, 236, 230), outline=(60, 60, 60), width=3 if es else 1)
    # muebles (por encima del suelo, por debajo de la cuadrícula)
    ids_planta = {s["id"] for s in planta}
    colores = {"piscina": (150, 200, 240), "arbol": (140, 185, 120), "jardinera": (170, 140, 110),
               "pergola": (232, 222, 200), "cama": (215, 205, 235), "sofa": (210, 210, 225)}
    for m in plano.get("muebles", []):
        if m.get("sala") not in ids_planta:
            continue
        w, f = (m["ancho"], m["fondo"]) if int(m.get("rot", 0)) % 2 == 0 else (m["fondo"], m["ancho"])
        a, b = max(m["x"], x0), max(m["z"], z0)
        c, e = min(m["x"] + w, x1), min(m["z"] + f, z1)
        if c <= a or e <= b:
            continue
        tipo = str(m.get("tipo", ""))
        color = next((v for k, v in colores.items() if tipo.startswith(k)), (214, 214, 214))
        dr.rectangle([P(a, b), P(c, e)], fill=color, outline=(130, 130, 130))
        pa, pc = P(a, b), P(c, e)
        if pc[0] - pa[0] > 34 and pc[1] - pa[1] > 12:
            nombre = (m.get("nombre") or tipo).replace("_", " ")[:22]
            dr.text(((pa[0] + pc[0]) / 2, (pa[1] + pc[1]) / 2), nombre, fill=(80, 80, 80), font=f_c, anchor="mm")
    # cuadrícula y letras de la sala del dispositivo
    ncol = int(sala["ancho"] / CASILLA + 0.999); nfil = int(sala["fondo"] / CASILLA + 0.999)
    for i in range(ncol + 1):
        x = min(sala["x"] + i * CASILLA, sala["x"] + sala["ancho"])
        dr.line([P(x, sala["z"]), P(x, sala["z"] + sala["fondo"])], fill=(205, 180, 140))
    for j in range(nfil + 1):
        z = min(sala["z"] + j * CASILLA, sala["z"] + sala["fondo"])
        dr.line([P(sala["x"], z), P(sala["x"] + sala["ancho"], z)], fill=(205, 180, 140))
    if px * CASILLA >= 14:
        for i in range(ncol):
            letra = LETRAS[i] if i < len(LETRAS) else "A" + LETRAS[i - len(LETRAS)]
            dr.text((P(sala["x"] + (i + .5) * CASILLA, 0)[0], P(0, sala["z"])[1] - 8), letra, fill=(150, 110, 50), font=f_c, anchor="ms")
        for j in range(nfil):
            dr.text((P(sala["x"], 0)[0] - 4, P(0, sala["z"] + (j + .5) * CASILLA)[1]), str(j + 1), fill=(150, 110, 50), font=f_c, anchor="rm")
    for s in planta:
        a, b, _, _ = caja(s)
        dr.text((P(a, b)[0] + 4, P(a, b)[1] + 3), s.get("nombre", ""), fill=(40, 40, 110), font=f_s)
    # resto de dispositivos de la planta
    for d in plano.get("dispositivos", []):
        if d is disp or d.get("sala") not in {s["id"] for s in planta} or not (x0 <= d["x"] <= x1 and z0 <= d["z"] <= z1):
            continue
        p = P(d["x"], d["z"])
        dr.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], fill=(150, 150, 150))
    # el dispositivo
    p = P(disp["x"], disp["z"])
    dr.ellipse([p[0] - 16, p[1] - 16, p[0] + 16, p[1] + 16], outline=(220, 30, 30), width=3)
    dr.ellipse([p[0] - 7, p[1] - 7, p[0] + 7, p[1] + 7], fill=(220, 30, 30), outline=(0, 0, 0))
    etiqueta = disp.get("nombre") or entity_id
    dr.text((p[0] + 20, p[1] - 8), etiqueta, fill=(160, 0, 0), font=f_s)
    titulo = (f"{PLANTAS.get(nivel, nivel)} · {sala.get('nombre')} · casilla {casilla(sala, disp['x'], disp['z'])}"
              f" · x {disp['x']:g} z {disp['z']:g}" + (f" · {disp['y']:g} m de alto" if disp.get("y") is not None else ""))
    dr.text((M, 10), titulo, fill=(0, 0, 0), font=f_t)
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
