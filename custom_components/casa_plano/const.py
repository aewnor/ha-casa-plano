"""Constantes de Casa plano."""

DOMAIN = "casa_plano"
CONF_URL = "url"
DEFAULT_URL = "http://192.168.50.137:8090"
SUBENTRY_UBICACION = "ubicacion"
CONF_ENTITY_ID = "entity_id"
CONF_DEVICE_ID = "device_id"
OPT_IMPORTADO = "importado"
INTERVALO = 60  # segundos entre lecturas del plano

# Iconos de 7x7 que sabe pintar el plano (casa-render.js ICONOS).
ICONOS = ["luz", "sensor", "camara", "altavoz", "pantalla", "clima", "robot", "enchufe", "radar", "otro"]
TIPOS = ["luz", "deshumidificador", "lavadora", "pantalla", "clima", "estor", "camara", "enchufe",
         "sensor", "radar", "robot", "altavoz", "coche", "otro"]
PLANTAS = {-1: "Sótano", 0: "Planta baja", 1: "Primer piso"}
CASILLA = 0.5  # metros por casilla (A1 = esquina noroeste de la sala)
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
