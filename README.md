# Casa plano (integración de Home Assistant)

Ubicación de cada dispositivo en el plano de la casa del hub (pi-games-hub, `/api/casa-plano`),
editable desde Home Assistant al estilo Battery Notes.

- Una subentrada `ubicacion` por entidad: sala → casilla (cuadrícula de 50 cm, A1 = esquina x/z mínima
  de la sala) o x/z en metros, altura, icono de 7×7, modelo, tipo y nombre.
- Por dispositivo: `sensor.<objeto>_ubicacion_plano` (sala, casilla, x, z, altura…) e
  `image.<objeto>_mapa_plano` (planta con la sala resaltada, la cuadrícula, los muebles y el punto).
- La fuente de verdad es el plano del hub: se lee `GET /api/casa-plano/plano` cada 60 s y se escribe con
  `POST /api/casa-plano/ubicacion`.

Instalación: copiar `custom_components/casa_plano` a `/config/custom_components/` y reiniciar HA.

Pruebas (Python 3.13 → HA 2026.2.x):

    python3 -m venv .venv && .venv/bin/pip install pytest-homeassistant-custom-component
    .venv/bin/python -m pytest -q tests

`conftest.py` añade este `custom_components` a la ruta del paquete porque el plugin de pruebas trae el suyo.

`DejaVuSans.ttf`: fuente DejaVu (licencia libre de Bitstream Vera/DejaVu), para dibujar la ñ y los acentos.
