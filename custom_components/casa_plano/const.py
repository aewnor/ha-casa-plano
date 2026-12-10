"""Constantes de Casa plano."""

DOMAIN = "casa_plano"
SUBENTRY_UBICACION = "ubicacion"
CONF_ENTITY_ID = "entity_id"
CONF_DEVICE_ID = "device_id"

STORAGE_KEY = "casa_plano.datos"  # áreas y dispositivos: la fuente de verdad está en HA
STORAGE_VERSION = 1
CARPETA_IMAGENES = "casa_plano"  # /config/casa_plano/<area>.png

PANEL_URL = "casa-plano"
PANEL_NOMBRE = "casa-plano-panel"
PANEL_JS = "/casa_plano/casa-plano-panel.js"
DISPOSITIVO_JS = "/casa_plano/casa-plano-dispositivo.js"  # tarjeta en la página de cada dispositivo
VERSION = "0.3.2"  # va en la URL de los JS para que el navegador no use los viejos

# Iconos de 7x7 que sabe pintar el plano (casa-render.js ICONOS).
ICONOS = ["luz", "sensor", "camara", "altavoz", "pantalla", "clima", "robot", "enchufe", "radar", "otro"]
TIPOS = ["luz", "deshumidificador", "lavadora", "pantalla", "clima", "estor", "camara", "enchufe",
         "sensor", "radar", "robot", "altavoz", "coche", "otro"]
PLANTAS = {-1: "Sótano", 0: "Planta baja", 1: "Primer piso"}
