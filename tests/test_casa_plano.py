"""Pruebas de casa_plano: áreas con imagen, posiciones en porcentaje y servicios, sin hub."""

import base64
import io

import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.casa_plano.const import DOMAIN


def png(ancho=200, alto=100) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (ancho, alto), (240, 240, 235)).save(buf, format="PNG")
    return buf.getvalue()


def b64(datos: bytes) -> str:
    return base64.b64encode(datos).decode()


async def _montar(hass):
    """Una entidad de luz con dispositivo en HA y la integración cargada sin plano todavía."""
    otra = MockConfigEntry(domain="test")
    otra.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=otra.entry_id, identifiers={("test", "luz1")}, name="Luz cocina")
    er.async_get(hass).async_get_or_create("light", "test", "luz1", suggested_object_id="cocina", device_id=dev.id, config_entry=otra)
    hass.states.async_set("light.cocina", "on", {"friendly_name": "Luz cocina"})
    entry = MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry, dev


async def _areas(hass):
    await hass.services.async_call(DOMAIN, "subir_area", {"area": "cocina", "nombre": "Cocina", "nivel": 0, "imagen": b64(png(200, 100))}, blocking=True)


async def test_flujo_usuario_crea_entrada_sin_hub(hass):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["title"] == "Casa plano"


async def test_subir_area_y_ubicar_sin_hub(hass):
    entry, _ = await _montar(hass)
    await _areas(hass)
    area = entry.runtime_data.data["areas"]["cocina"]
    assert area["ancho_px"] == 200 and area["alto_px"] == 100 and area["imagen"] == "cocina.png"
    await hass.services.async_call(DOMAIN, "ubicar", {"entity_id": "light.cocina", "area": "cocina", "u": 0.25, "v": 0.5, "y": 2.4, "orientacion": 450}, blocking=True)
    d = entry.runtime_data.data["dispositivos"]["light.cocina"]
    assert d["u"] == 0.25 and d["v"] == 0.5 and d["y"] == 2.4 and d["orientacion"] == 90
    assert len(entry.subentries) == 1  # la subentrada la crea la recarga del alta
    st = hass.states.get("sensor.cocina_ubicacion_plano")
    assert st is not None and st.state == "Cocina"
    assert st.attributes["u"] == 0.25 and st.attributes["altura"] == 2.4 and st.attributes["orientacion"] == 90


async def test_ubicar_rechaza_area_desconocida_y_rango(hass):
    entry, _ = await _montar(hass)
    with pytest.raises(HomeAssistantError, match="área desconocida"):
        await hass.services.async_call(DOMAIN, "ubicar", {"entity_id": "light.cocina", "area": "nada", "u": 0.1, "v": 0.1}, blocking=True)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "ubicar", {"entity_id": "light.cocina", "area": "cocina", "u": 1.5, "v": 0.1}, blocking=True)


async def test_quitar_dispositivo(hass):
    entry, _ = await _montar(hass)
    await _areas(hass)
    await hass.services.async_call(DOMAIN, "ubicar", {"entity_id": "light.cocina", "area": "cocina", "u": 0.1, "v": 0.1}, blocking=True)
    await hass.services.async_call(DOMAIN, "ubicar", {"entity_id": "light.cocina", "area": "cocina", "u": 0.1, "v": 0.1, "quitar": True}, blocking=True)
    assert "light.cocina" not in entry.runtime_data.data["dispositivos"]


async def test_subir_area_no_png(hass):
    await _montar(hass)
    with pytest.raises(HomeAssistantError, match="PNG"):
        await hass.services.async_call(DOMAIN, "subir_area", {"area": "cocina", "imagen": b64(b"jpg no es")}, blocking=True)


async def test_subir_datos_crea_subentradas_y_conserva_imagen(hass):
    entry, _ = await _montar(hass)
    await hass.services.async_call(DOMAIN, "subir_datos", {
        "areas": [{"id": "cocina", "nombre": "Cocina", "nivel": 0, "imagen": b64(png())}],
        "dispositivos": [{"entity_id": "light.cocina", "area": "cocina", "u": 0.5, "v": 0.5, "y": 1.0, "x": 9, "sala": "sala2"}],
    }, blocking=True)
    await hass.async_block_till_done()
    assert len(entry.subentries) == 1
    d = entry.runtime_data.data["dispositivos"]["light.cocina"]
    assert "x" not in d and "sala" not in d  # solo los campos del modelo nuevo
    assert hass.states.get("sensor.cocina_ubicacion_plano").state == "Cocina"


async def test_imagen_mapa_con_marca(hass, hass_client):
    entry, dev = await _montar(hass)
    await _areas(hass)
    await hass.services.async_call(DOMAIN, "ubicar", {"entity_id": "light.cocina", "area": "cocina", "u": 0.5, "v": 0.5}, blocking=True)
    await hass.async_block_till_done()
    st = hass.states.get("image.cocina_mapa_plano")
    assert st is not None
    assert er.async_get(hass).async_get("image.cocina_mapa_plano").device_id == dev.id
    client = await hass_client()
    r = await client.get(st.attributes["entity_picture"])
    assert r.status == 200
    assert (await r.read())[:8] == b"\x89PNG\r\n\x1a\n"


async def test_reconfigurar_lleva_al_panel(hass):
    entry, _ = await _montar(hass)
    await _areas(hass)
    await hass.services.async_call(DOMAIN, "ubicar", {"entity_id": "light.cocina", "area": "cocina", "u": 0.1, "v": 0.1}, blocking=True)
    await hass.async_block_till_done()
    sub = next(iter(entry.subentries.values()))
    r = await entry.start_subentry_reconfigure_flow(hass, sub.subentry_id)
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "abrir_panel"
    assert r["description_placeholders"]["enlace"].startswith("/casa-plano?dispositivo=")


async def test_websocket_estado(hass, hass_ws_client):
    await _montar(hass)
    await _areas(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "casa_plano/estado"})
    r = await ws.receive_json()
    assert r["success"] and r["result"]["areas"][0]["id"] == "cocina"
    await ws.send_json({"id": 2, "type": "casa_plano/imagen", "area": "cocina"})
    r = await ws.receive_json()
    assert r["success"] and base64.b64decode(r["result"]["imagen"])[:4] == b"\x89PNG"


async def test_websocket_imagen_rechaza_areas_no_validas(hass, hass_ws_client):
    """casa_plano/imagen solo lee áreas guardadas: ni ../ ni rutas absolutas ni áreas que no existen."""
    await _montar(hass)
    await _areas(hass)
    ws = await hass_ws_client(hass)
    for n, area in enumerate(["../../secrets", "/etc/passwd", "cocina/../cocina", "Cocina"], start=1):
        await ws.send_json({"id": n, "type": "casa_plano/imagen", "area": area})
        r = await ws.receive_json()
        assert not r["success"] and r["error"]["code"] == "area_invalida"
    await ws.send_json({"id": 10, "type": "casa_plano/imagen", "area": "salon"})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "area_desconocida"


async def test_websocket_solo_admin(hass, hass_ws_client, hass_read_only_access_token):
    await _montar(hass)
    await _areas(hass)
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json({"id": 1, "type": "casa_plano/estado"})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "unauthorized"
    await ws.send_json({"id": 2, "type": "casa_plano/imagen", "area": "cocina"})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "unauthorized"


async def test_leer_imagen_no_sale_de_la_carpeta(hass):
    """Defensa en profundidad: el coordinador tampoco lee fuera de su carpeta."""
    entry, _ = await _montar(hass)
    await _areas(hass)
    coordinador = entry.runtime_data
    assert (await coordinador.async_leer_imagen("cocina"))[:4] == b"\x89PNG"
    for area in ("../../secrets", "/etc/passwd", "desconocida"):
        with pytest.raises(ValueError):
            await coordinador.async_leer_imagen(area)
    with pytest.raises(ValueError):
        coordinador._ruta("../fuera")


async def test_subir_area_con_marco_recoloca_en_metros(hass):
    """Al cambiar la imagen por otra con más contexto, el dispositivo sigue en el mismo sitio."""
    entry, _ = await _montar(hass)
    await _areas(hass)  # imagen v0.2 sin marco: 0..4 m × 0..2 m
    await hass.services.async_call(DOMAIN, "ubicar", {"entity_id": "light.cocina", "area": "cocina", "u": 0.25, "v": 0.5}, blocking=True)
    # nueva imagen de 0..8 m × −1..3 m: el punto (1 m, 1 m) pasa a u 0.125, v 0.5
    await hass.services.async_call(DOMAIN, "subir_area", {
        "area": "cocina", "nombre": "Cocina", "imagen": b64(png(400, 200)),
        "marco_m": [0, -1, 8, 3], "marco_anterior_m": [0, 0, 4, 2]}, blocking=True)
    d = entry.runtime_data.data["dispositivos"]["light.cocina"]
    assert (d["u"], d["v"]) == (0.125, 0.5)
    assert entry.runtime_data.data["areas"]["cocina"]["marco_m"] == [0, -1, 8, 3]
    # misma imagen otra vez: el marco guardado manda y no se mueve nada
    await hass.services.async_call(DOMAIN, "subir_area", {
        "area": "cocina", "imagen": b64(png(400, 200)), "marco_m": [0, -1, 8, 3], "marco_anterior_m": [0, 0, 4, 2]}, blocking=True)
    d = entry.runtime_data.data["dispositivos"]["light.cocina"]
    assert (d["u"], d["v"]) == (0.125, 0.5)


async def test_subir_area_marco_invalido(hass):
    await _montar(hass)
    with pytest.raises(HomeAssistantError, match="ancho y fondo"):
        await hass.services.async_call(DOMAIN, "subir_area", {"area": "cocina", "imagen": b64(png()), "marco_m": [4, 0, 0, 2]}, blocking=True)


def test_marcar_pinta_otros_y_pie():
    from custom_components.casa_plano.mapa import marcar
    base = png(400, 200)
    solo = Image.open(io.BytesIO(marcar(base, 0.5, 0.5, 90, "Luz", [], "")))
    con = Image.open(io.BytesIO(marcar(base, 0.5, 0.5, 90, "Luz", [(0.1, 0.1)], "Luz · 1.2 m de alto")))
    assert con.size == (400, 200)
    assert solo.getpixel((40, 20)) != con.getpixel((40, 20))  # punto gris del otro dispositivo
