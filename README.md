# Casa plano (integración de Home Assistant)

El plano de la casa vive en HA. Cada **área** (una habitación o un grupo de piezas) tiene una
**imagen de planta** (PNG), y cada **dispositivo** tiene una posición sobre esa imagen. No hace
falta el hub: una instalación pública sube su imagen y coloca los dispositivos desde aquí.

- Posición: `u` y `v` entre 0 y 1 (porcentaje de la imagen; `u` de izquierda a derecha, `v` de arriba
  abajo). Altura en metros. Orientación en grados en sentido horario desde arriba de la imagen
  (0 = arriba, 90 = derecha).
- Panel «Casa plano» en la barra lateral (solo administradores): elige el área, sube su imagen, toca la
  imagen para colocar una entidad o arrástrala, y ajusta nombre, altura y orientación.
- Servicios:
  - `casa_plano.subir_area`: sube o sustituye la imagen de un área (`area`, `imagen` en base64,
    `nombre`, `nivel`). Las posiciones de sus dispositivos se conservan.
  - `casa_plano.subir_datos`: sustituye todas las áreas y dispositivos (lo usa el hub, ver
    `pi-games-hub/scripts/casa-plano-ha.py`).
  - `casa_plano.ubicar`: crea, mueve o quita (`quitar: true`) un dispositivo.
- Por dispositivo: `sensor.<objeto>_ubicacion_plano` (área, u, v, altura, orientación) e
  `image.<objeto>_mapa_plano` (la imagen del área con el punto marcado).
- Almacenamiento: `.storage/casa_plano.datos` (áreas y dispositivos) y `/config/casa_plano/<área>.png`.

Cada dispositivo colocado tiene una subentrada «ubicación» (Battery Notes): se crean solas al arrancar
o al recargar tras un alta. La subentrada permite cambiar área, posición y datos con un formulario.

Instalación: copiar `custom_components/casa_plano` a `/config/custom_components/` y reiniciar HA.

Pruebas (Python 3.13, HA 2026.2.x):

    python3 -m venv .venv && .venv/bin/pip install pytest-homeassistant-custom-component
    .venv/bin/python -m pytest -q tests

`conftest.py` añade este `custom_components` a la ruta del paquete porque el plugin de pruebas trae el suyo.

`DejaVuSans.ttf`: fuente DejaVu (licencia libre de Bitstream Vera/DejaVu), para dibujar la ñ y los acentos.
