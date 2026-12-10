# Casa plano (integración de Home Assistant)

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Donar con PayPal](https://img.shields.io/badge/Donar-PayPal-blue.svg)](https://www.paypal.me/sergi.gavilan)

## Instalación

- **HACS:** HACS → ⋮ → Repositorios personalizados → `https://github.com/aewnor/ha-casa-plano` (tipo *Integración*) → Descargar → reiniciar HA → Ajustes → Dispositivos y servicios → Añadir integración → *Casa plano*.
- **Manual:** copia `custom_components/casa_plano` a `/config/custom_components/` y reinicia.

Requiere Home Assistant 2026.3 o posterior (subentradas de configuración).

## Apoyo

Si te resulta útil, puedes invitarme a un café: [paypal.me/sergi.gavilan](https://www.paypal.me/sergi.gavilan). ¡Gracias!

---

El plano de la casa vive en HA. Cada **área** (una habitación o un grupo de piezas) tiene una
**imagen de planta** (PNG), y cada **dispositivo** tiene una posición sobre esa imagen. No hace
falta el hub: una instalación pública sube su imagen y coloca los dispositivos desde aquí.

- Posición: `u` y `v` entre 0 y 1 (porcentaje de la imagen; `u` de izquierda a derecha, `v` de arriba
  abajo). Altura en metros. Orientación en grados en sentido horario desde arriba de la imagen
  (0 = arriba, 90 = derecha).
- Panel «Casa plano» en la barra lateral (solo administradores): elige el área, sube su imagen, toca la
  imagen para colocar una entidad o arrástrala, y ajusta nombre, altura y orientación.
- Desde el propio dispositivo: la página de cada dispositivo de HA (Ajustes → Dispositivos) lleva
  una tarjeta «Casa plano» con dónde está y un botón «Ubicar en el plano» / «Cambiar ubicación».
  Abre el panel con `/casa-plano?dispositivo=<device_id>`: si ya está colocado, sale seleccionado en
  su área; si no, queda listo para colocarlo con un toque en el área que se llame como la suya en HA.
  HA no deja que una integración añada cosas a la página de un dispositivo ajeno, así que la tarjeta
  la pone `www/casa-plano-dispositivo.js`, cargado en todo el frontend (`add_extra_js_url`). Si una
  versión futura de HA cambia esa página y no encuentra dónde ponerla, simplemente no aparece.
- Servicios:
  - `casa_plano.subir_area`: sube o sustituye la imagen de un área (`area`, `imagen` en base64,
    `nombre`, `nivel`). Sin marco, las posiciones (u, v) se conservan tal cual. Con `marco_m`
    (`[x0, z0, x1, z1]` en metros de lo que cubre la imagen) HA recalcula u y v de los dispositivos
    del área para que sigan en el mismo sitio si la imagen nueva abarca más o menos; el marco viejo
    es el guardado o, si no lo hay, `marco_anterior_m`.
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
