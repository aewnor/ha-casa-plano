// Tarjeta «Casa plano» en la página de cada dispositivo de Home Assistant.
//
// HA no deja que una integración añada nada a la página de un dispositivo que no es suyo, así
// que este módulo (cargado en todo el frontend con add_extra_js_url) busca la página abierta y
// le pone debajo de la ficha del dispositivo una tarjeta con dónde está en el plano y un botón
// que abre el panel «Casa plano» con ese dispositivo listo para colocar. Si HA cambia su
// página y no encuentra dónde ponerla, no hace nada.

const RUTA = /^\/config\/devices\/device\/([^/?#]+)/;
const ID = "casa-plano-tarjeta";

const t = (es, en) => ((document.querySelector("home-assistant")?.hass?.language || navigator.language || "en").startsWith("es") ? es : en);

const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Busca un elemento atravesando shadow roots (la página del dispositivo está a varios niveles).
function buscar(raiz, selector, prof = 0) {
  if (!raiz || prof > 12) return null;
  const directo = raiz.querySelector?.(selector);
  if (directo) return directo;
  for (const el of raiz.querySelectorAll?.("*") ?? []) {
    if (el.shadowRoot) {
      const r = buscar(el.shadowRoot, selector, prof + 1);
      if (r) return r;
    }
  }
  return null;
}

function navegar(url) {
  history.pushState(null, "", url);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
}

let estado = null;      // respuesta de casa_plano/estado
let pedido = 0;         // marca de tiempo del último pedido

async function cargarEstado(hass, forzar) {
  if (!forzar && estado && Date.now() - pedido < 5000) return estado;
  pedido = Date.now();
  try {
    estado = await hass.callWS({ type: "casa_plano/estado" });
  } catch {
    estado = null;
  }
  return estado;
}

async function pintar(forzar = false) {
  const m = location.pathname.match(RUTA);
  if (!m) return;
  const ha = document.querySelector("home-assistant");
  const hass = ha?.hass;
  if (!hass) return;
  const pagina = buscar(ha.shadowRoot, "ha-config-device-page");
  const raiz = pagina?.shadowRoot;
  if (!raiz) return;
  const ficha = raiz.querySelector("ha-device-info-card");
  if (!ficha) return;
  const idDispositivo = decodeURIComponent(m[1]);
  const datos = await cargarEstado(hass, forzar);
  if (!datos) return; // integración sin configurar: no se enseña nada

  const entidades = Object.values(hass.entities || {}).filter((e) => e.device_id === idDispositivo);
  const ids = new Set(entidades.map((e) => e.entity_id));
  const colocado = datos.dispositivos.find((d) => ids.has(d.entity_id));
  const area = colocado && datos.areas.find((a) => a.id === colocado.area);
  // solo tiene sentido en dispositivos con alguna entidad propia (no las de Casa plano)
  if (!entidades.some((e) => e.platform !== "casa_plano")) return;

  let tarjeta = raiz.getElementById(ID);
  if (!tarjeta) {
    tarjeta = document.createElement("ha-card");
    tarjeta.id = ID;
    tarjeta.setAttribute("outlined", "");
    tarjeta.style.cssText = "display:block;margin-top:16px;padding:12px 16px";
    ficha.insertAdjacentElement("afterend", tarjeta);
  }
  const texto = colocado
    ? `${t("En el plano", "On the plan")}: <b>${esc(area?.nombre || colocado.area)}</b>${colocado.y != null ? ` · ${Number(colocado.y).toFixed(2)} m ${t("de alto", "high")}` : ""}`
    : t("Este dispositivo todavía no está en el plano de la casa.", "This device is not on the floor plan yet.");
  const boton = hass.user?.is_admin
    ? `<button type="button" style="font:inherit;padding:8px 14px;border-radius:18px;border:none;cursor:pointer;background:var(--primary-color);color:var(--text-primary-color,#fff)">${colocado ? t("Cambiar ubicación", "Change location") : t("Ubicar en el plano", "Place on the floor plan")}</button>`
    : "";
  const huella = texto + boton;
  if (tarjeta.dataset.huella === huella) return;
  tarjeta.dataset.huella = huella;
  tarjeta.innerHTML = `
    <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">
      <ha-icon icon="mdi:floor-plan" style="color:var(--state-icon-color)"></ha-icon>
      <div style="flex:1 1 160px">${texto}</div>
      ${boton}
    </div>`;
  const b = tarjeta.querySelector("button");
  if (b) b.onclick = () => navegar(`/casa-plano?dispositivo=${encodeURIComponent(idDispositivo)}`);
}

// La página del dispositivo se monta un poco después del cambio de ruta y se repinta sola:
// se revisa al navegar y cada 2 s mientras se está en ella (la tarjeta no se duplica).
let reloj = null;
function vigilar() {
  if (RUTA.test(location.pathname)) {
    pintar(true);
    if (!reloj) reloj = setInterval(() => (RUTA.test(location.pathname) ? pintar() : (clearInterval(reloj), (reloj = null))), 2000);
  }
}

if (!window.__casaPlanoDispositivo) {
  window.__casaPlanoDispositivo = true;
  window.addEventListener("location-changed", () => setTimeout(vigilar, 300));
  window.addEventListener("popstate", () => setTimeout(vigilar, 300));
  setTimeout(vigilar, 1500);
}
