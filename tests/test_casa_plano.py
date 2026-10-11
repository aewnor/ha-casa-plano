"""Pruebas de humo de casa_plano contra un hub falso."""
import json
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

URL = "http://hub.test"
PLANO = {
  "rev": 7,
  "salas": [{"id": "sala2", "nombre": "cocina", "nivel": 0, "x": 12, "z": -0.5, "ancho": 3.5, "fondo": 3.5},
            {"id": "calle", "nombre": "Calle", "nivel": 0, "x": -3.5, "z": -0.5, "ancho": 2.5, "fondo": 5}],
  "dispositivos": [{"id": "d1", "sala": "sala2", "entity_id": "light.cocina", "nombre": "Luz cocina", "x": 12.25, "z": 0.25, "y": 2.4, "icono": "luz"}],
  "modelos": [{"id": "aire", "nombre": "Aire acondicionado"}],
}

async def _montar(hass, aioclient_mock, importado=False):
    aioclient_mock.get(URL + "/api/casa-plano/plano", json=PLANO)
    reg = dr.async_get(hass)
    otra = MockConfigEntry(domain="test"); otra.add_to_hass(hass)
    dev = reg.async_get_or_create(config_entry_id=otra.entry_id, identifiers={("test", "luz1")}, name="Luz cocina")
    er.async_get(hass).async_get_or_create("light", "test", "luz1", suggested_object_id="cocina", device_id=dev.id, config_entry=otra)
    hass.states.async_set("light.cocina", "on")
    entry = MockConfigEntry(domain="casa_plano", data={"url": URL}, options={"importado": importado}, unique_id="casa_plano")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry, dev

async def test_flujo_principal(hass, aioclient_mock):
    aioclient_mock.get(URL + "/api/casa-plano/plano", json=PLANO)
    r = await hass.config_entries.flow.async_init("casa_plano", context={"source": SOURCE_USER})
    assert r["type"] is FlowResultType.FORM
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"url": URL})
    assert r["type"] is FlowResultType.CREATE_ENTRY

async def test_importa_y_crea_sensor(hass, aioclient_mock):
    entry, dev = await _montar(hass, aioclient_mock)
    assert len(entry.subentries) == 1
    st = hass.states.get("sensor.cocina_ubicacion_plano")
    assert st is not None, [s.entity_id for s in hass.states.async_all()]
    assert st.state == "cocina"
    assert st.attributes["casilla"] == "A2"
    assert st.attributes["x"] == 12.25 and st.attributes["altura"] == 2.4 and st.attributes["icono"] == "luz"
    ent = er.async_get(hass).async_get("sensor.cocina_ubicacion_plano")
    assert ent.device_id == dev.id
    assert entry.options["importado"] is True

async def test_reconfigurar_por_casilla(hass, aioclient_mock):
    entry, _ = await _montar(hass, aioclient_mock)
    aioclient_mock.post(URL + "/api/casa-plano/ubicacion", json={"rev": 8})
    sub = next(iter(entry.subentries.values()))
    r = await entry.start_subentry_reconfigure_flow(hass, sub.subentry_id)
    assert r["step_id"] == "sala"
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"sala": "sala2"})
    assert r["step_id"] == "posicion"
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"casilla": "C4", "altura": 1.5, "icono": "sensor", "modelo": "auto", "tipo": "auto"})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "reconfigure_successful", r
    llamada = [c for c in aioclient_mock.mock_calls if c[0] == "POST"][-1]
    cuerpo = llamada[2]
    assert cuerpo["x"] == 13.25 and cuerpo["z"] == 1.25 and cuerpo["icono"] == "sensor" and cuerpo["modelo"] == "" and cuerpo["sala"] == "sala2"

async def test_alta_nueva(hass, aioclient_mock):
    entry, _ = await _montar(hass, aioclient_mock)
    hass.states.async_set("sensor.nevera", "5")
    aioclient_mock.post(URL + "/api/casa-plano/ubicacion", json={"rev": 8})
    r = await hass.config_entries.subentries.async_init((entry.entry_id, "ubicacion"), context={"source": SOURCE_USER})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"entity_id": "sensor.nevera"})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"sala": "sala2"})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"casilla": "zz", "icono": "auto", "modelo": "auto", "tipo": "auto"})
    assert r["errors"] == {"casilla": "casilla_mala"}
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"x": 13.0, "z": 0.0, "icono": "auto", "modelo": "aire", "tipo": "sensor", "nombre": "Nevera"})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r
    await hass.async_block_till_done()
    assert len(entry.subentries) == 2

async def test_hub_rechaza(hass, aioclient_mock):
    entry, _ = await _montar(hass, aioclient_mock)
    aioclient_mock.post(URL + "/api/casa-plano/ubicacion", status=400, json={"error": "fuera de cocina"})
    sub = next(iter(entry.subentries.values()))
    r = await entry.start_subentry_reconfigure_flow(hass, sub.subentry_id)
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"sala": "sala2"})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"x": 12.5, "z": 0.5, "icono": "auto", "modelo": "auto", "tipo": "auto"})
    assert r["errors"] == {"base": "hub"}
    assert "fuera de cocina" in r["description_placeholders"]["error"]

async def test_imagen_mapa(hass, aioclient_mock, hass_client):
    entry, dev = await _montar(hass, aioclient_mock)
    st = hass.states.get("image.cocina_mapa_plano")
    assert st is not None
    ent = er.async_get(hass).async_get("image.cocina_mapa_plano")
    assert ent.device_id == dev.id
    client = await hass_client()
    r = await client.get(st.attributes["entity_picture"])
    assert r.status == 200
    cuerpo = await r.read()
    assert cuerpo[:8] == b"\x89PNG\r\n\x1a\n"
