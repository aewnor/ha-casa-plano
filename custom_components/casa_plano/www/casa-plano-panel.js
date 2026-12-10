// Panel «Casa plano» de la barra lateral de Home Assistant.
//
// Sube la imagen de planta de un área y coloca sobre ella los dispositivos tocando la
// imagen (o arrastrándolos). Las posiciones van en porcentaje de la imagen (0–1) y se
// guardan con casa_plano.ubicar; no hace falta el hub. Orientación: grados en sentido
// horario desde arriba de la imagen (0 = arriba, 90 = derecha).
//
// Entidades que se ofrecen para colocar: las de HA que no tienen área y aún no están en el plano.
//
// Enlace directo: /casa-plano?dispositivo=<device_id> (lo usa la tarjeta de la página de cada
// dispositivo) abre el panel con ese dispositivo: si ya está en el plano, seleccionado en su
// área; si no, listo para colocarlo con un toque en el área que se llame como la suya en HA.

const DOMINIOS = ["light", "switch", "camera", "media_player", "climate", "fan", "vacuum", "cover",
  "binary_sensor", "sensor", "lock", "remote"];
const RE_AREA = /^[a-z0-9_]{1,40}$/;
const TAMANO_MAX = 8 * 1024 * 1024;

const ESTILO = `
  :host { display: block; height: 100%; box-sizing: border-box; color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, system-ui, sans-serif); }
  .rejilla { display: grid; grid-template-columns: minmax(260px, 340px) minmax(0, 1fr); gap: 12px; padding: 12px; box-sizing: border-box; }
  @media (max-width: 800px) { .rejilla { grid-template-columns: 1fr; } }
  .tarjeta { background: var(--card-background-color, #1c1c1c); border-radius: 12px; padding: 12px; box-sizing: border-box; min-width: 0; }
  h2 { font-size: 16px; margin: 0 0 8px; }
  select, input, button { font: inherit; box-sizing: border-box; padding: 6px 8px; border-radius: 8px; border: 1px solid var(--divider-color, #444); background: var(--secondary-background-color, #2a2a2a); color: var(--primary-text-color); max-width: 100%; }
  button { cursor: pointer; }
  button.pri { background: var(--primary-color, #03a9f4); color: #fff; border: none; }
  button:disabled { opacity: .5; cursor: default; }
  .fila { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 8px; }
  .fila > * { flex: 1 1 120px; }
  label { display: flex; flex-direction: column; gap: 4px; font-size: 13px; }
  ul { list-style: none; margin: 8px 0 0; padding: 0; max-height: 42vh; overflow: auto; }
  li { padding: 6px 8px; border-radius: 8px; cursor: pointer; display: flex; justify-content: space-between; gap: 8px; }
  li:hover { background: var(--secondary-background-color, #2a2a2a); }
  li.sel { background: var(--secondary-background-color, #2a2a2a); outline: 1px solid var(--primary-color, #03a9f4); }
  li .pl { opacity: .65; font-size: 12px; text-align: right; }
  .grupo { font-size: 12px; opacity: .7; margin: 10px 0 2px; }
  .ayuda { font-size: 12px; opacity: .75; margin: 6px 0; min-height: 1em; }
  .lienzo { margin-top: 8px; }
  canvas { width: 100%; height: auto; display: block; border-radius: 12px; background: #0e1420; touch-action: none; }
  .aviso { color: var(--error-color, #db4437); }
  [hidden] { display: none !important; }
  .enlace select { width: 100%; }
  .enlace label { min-width: 0; flex: 1 1 200px; }
  @media (max-width: 800px) { .rejilla.con-enlace > .tarjeta:last-child { order: -1; } }
  .enlace { border: 1px solid var(--primary-color, #03a9f4); border-radius: 10px; padding: 8px 10px; margin-bottom: 8px; font-size: 14px; }
`;

// Idioma de la interfaz: español si HA está en español, inglés en cualquier otro caso.
const t = (es, en) => ((document.querySelector("home-assistant")?.hass?.language || navigator.language || "en").startsWith("es") ? es : en);

const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

class CasaPlanoPanel extends HTMLElement {
  constructor() {
    super();
    this._hass = null;
    this._listo = false;
    this._datos = { areas: [], dispositivos: [] };
    this._area = null;
    this._sel = null;      // entity_id del dispositivo seleccionado
    this._pendiente = null; // entity_id (sin ubicar) que se va a colocar con el próximo toque
    this._imgs = {};       // área → HTMLImageElement
    this._arrastre = null;
    this._vista = null;    // para convertir puntero → imagen
    this._enlace = null;   // {dispositivo, nombre, entidades: [{id, nombre}]} si se abrió desde un dispositivo
    this._construir();
    window.addEventListener("location-changed", () => setTimeout(() => this._leerEnlace(), 0));
  }

  set hass(h) {
    this._hass = h;
    if (!this._listo) { this._listo = true; this._cargarEstado(); }
    // HA avisa en cada cambio de estado: se repinta la lista como mucho cada 0,5 s
    if (!this._repinta) this._repinta = setTimeout(() => { this._repinta = null; this._pintarListas(); }, 500);
  }

  _construir() {
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>${ESTILO}</style>
      <div class="rejilla">
        <div class="tarjeta">
          <h2>${t("Áreas","Areas")}</h2>
          <select id="area" aria-label="${t("Área","Area")}"></select>
          <div class="fila">
            <button id="nueva" type="button">${t("Nueva área…","New area…")}</button>
            <button id="subir" class="pri" type="button">${t("Subir imagen…","Upload image…")}</button>
            <input id="archivo" type="file" accept="image/png" hidden>
          </div>
          <p class="ayuda" id="avisoArea"></p>
          <h2 style="margin-top:12px">${t("Dispositivos","Devices")}</h2>
          <input id="buscar" type="search" placeholder="${t("Buscar…","Search…")}" autocomplete="off" style="width:100%">
          <ul id="lista"></ul>
        </div>
        <div class="tarjeta">
          <div id="enlace" class="enlace" hidden>
            <div id="enlaceTexto"></div>
            <div class="fila">
              <label id="enlaceEnt" hidden>${t("Entidad","Entity")}<select id="enlaceSel"></select></label>
              <button id="volver" type="button" style="flex:0 0 auto">${t("← Volver al dispositivo","← Back to device")}</button>
            </div>
          </div>
          <div id="titulo" class="ayuda" style="font-size:14px;opacity:1">${t("Elige un área…","Pick an area…")}</div>
          <div class="lienzo"><canvas id="lienzo" width="900" height="600"></canvas></div>
          <p class="ayuda" id="estado"></p>
          <div id="ficha" hidden>
            <div class="fila">
              <label>${t("Nombre","Name")}<input id="nombre" type="text" maxlength="60"></label>
              <label>${t("Altura (m)","Height (m)")}<input id="y" type="number" step="0.05" min="0" max="10"></label>
              <label>${t("Orientación (°)","Orientation (°)")}<input id="ori" type="number" step="5" min="0" max="359" placeholder="${t("sin orientación","none")}"></label>
            </div>
            <div class="fila"><button id="quitar" type="button">${t("Quitar del plano","Remove from plan")}</button></div>
          </div>
        </div>
      </div>`;
    this._el = (id) => root.getElementById(id);
    this._el("area").onchange = () => {
      this._area = this._el("area").value || null;
      // desde un dispositivo, al cambiar de área se sigue colocando ese mismo dispositivo
      const enlace = this._enlace && this._porEntidad(this._sel) && this._enlace.entidades.some((e) => e.id === this._sel) ? this._sel : null;
      this._pendiente = enlace || (this._enlace ? this._pendiente : null);
      this._sel = null;
      this._pintarTodo();
    };
    this._el("nueva").onclick = () => this._nuevaArea();
    this._el("subir").onclick = () => this._el("archivo").click();
    this._el("archivo").onchange = (ev) => this._subirImagen(ev.target.files[0]);
    this._el("buscar").oninput = () => this._pintarListas();
    this._el("nombre").onchange = () => this._guardarCampo({ nombre: this._el("nombre").value });
    this._el("y").onchange = () => this._guardarCampo({ y: Number(this._el("y").value) });
    this._el("ori").onchange = () => { const v = this._el("ori").value; this._guardarCampo({ orientacion: v === "" ? null : Number(v) }); };
    this._el("quitar").onclick = () => this._quitar();
    this._el("volver").onclick = () => {
      const id = this._enlace?.dispositivo;
      history.pushState(null, "", id ? `/config/devices/device/${encodeURIComponent(id)}` : "/config/devices/dashboard");
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    };
    this._el("enlaceSel").onchange = () => { this._pendiente = this._el("enlaceSel").value; this._pintarTodo(); };
    const c = this._el("lienzo");
    c.onpointerdown = (ev) => this._pulsar(ev);
    c.onpointermove = (ev) => this._mover(ev);
    c.onpointerup = (ev) => this._soltar(ev);
    c.onpointercancel = (ev) => this._soltar(ev);
    window.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && this._pendiente) { this._pendiente = null; this._avisar(""); this._pintarTodo(); } });
  }

  // ------------------------------------------------------------ datos
  async _cargarEstado() {
    try {
      this._datos = await this._hass.callWS({ type: "casa_plano/estado" });
    } catch (err) {
      this._avisar(err.message || err, true);
      return;
    }
    if (!this._area || !this._datos.areas.some((a) => a.id === this._area)) this._area = this._datos.areas[0]?.id ?? null;
    if (!this._enlaceLeido) { this._enlaceLeido = true; this._leerEnlace(); }
    this._pintarTodo();
  }

  // ------------------------------------------------------------ enlace desde un dispositivo
  _leerEnlace() {
    if (!this._hass || !this._enlaceLeido || !location.pathname.startsWith("/casa-plano")) return;
    const id = new URLSearchParams(location.search).get("dispositivo");
    if (!id || id === this._enlace?.dispositivo) { if (!id) { this._enlace = null; this._pintarEnlace(); } return; }
    const h = this._hass;
    const dev = h.devices?.[id];
    const prioridad = (e) => { const i = DOMINIOS.indexOf(e.split(".")[0]); return i < 0 ? 99 : i; };
    const entidades = Object.values(h.entities || {})
      .filter((e) => e.device_id === id && e.platform !== "casa_plano" && !e.hidden && h.states[e.entity_id])
      .map((e) => ({ id: e.entity_id, nombre: h.states[e.entity_id].attributes?.friendly_name || e.entity_id, diag: !!e.entity_category }))
      .sort((a, b) => a.diag - b.diag || prioridad(a.id) - prioridad(b.id) || a.nombre.localeCompare(b.nombre, "es"));
    const nombre = dev?.name_by_user || dev?.name || entidades[0]?.nombre || id;
    this._enlace = { dispositivo: id, nombre, entidades };
    const colocado = this._datos.dispositivos.find((d) => entidades.some((e) => e.id === d.entity_id));
    this._pendiente = null;
    if (colocado) {
      this._area = colocado.area;
      this._sel = colocado.entity_id;
      this._avisar(t(`«${nombre}» ya está en el plano: arrástralo para moverlo o cambia de área y toca donde está.`, `"${nombre}" is already on the plan: drag it to move it, or switch area and tap where it is.`));
    } else if (entidades.length) {
      // área del plano con el mismo nombre que el área del dispositivo en HA, si la hay
      const norm = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toLowerCase();
      const areaHA = norm(h.areas?.[dev?.area_id]?.name);
      const igual = areaHA && this._datos.areas.find((a) => norm(a.nombre) === areaHA);
      if (igual) this._area = igual.id;
      this._sel = null;
      this._pendiente = entidades[0].id;
      this._avisar(t(`Elige el área si no es esta y toca en la imagen dónde está «${nombre}».`, `Pick the area if it is not this one and tap the image where "${nombre}" is.`));
    } else {
      this._avisar(t(`«${nombre}» no tiene entidades que se puedan colocar.`, `"${nombre}" has no entities that can be placed.`), true);
    }
    this._pintarTodo();
  }

  _pintarEnlace() {
    const e = this._enlace;
    this._el("enlace").hidden = !e;
    this.shadowRoot.querySelector(".rejilla").classList.toggle("con-enlace", !!e);
    if (!e) return;
    const colocado = this._datos.dispositivos.find((d) => e.entidades.some((x) => x.id === d.entity_id));
    this._el("enlaceTexto").innerHTML = colocado
      ? `📍 <b>${esc(e.nombre)}</b> · ${t("en", "in")} ${esc(this._datos.areas.find((a) => a.id === colocado.area)?.nombre || colocado.area)}`
      : `📍 ${t("Ubicando", "Placing")} <b>${esc(e.nombre)}</b>`;
    const sel = this._el("enlaceSel");
    const varias = !colocado && e.entidades.length > 1;
    this._el("enlaceEnt").hidden = !varias;
    if (varias) {
      sel.innerHTML = e.entidades.map((x) => `<option value="${esc(x.id)}">${esc(x.nombre)} (${esc(x.id)})</option>`).join("");
      sel.value = this._pendiente || e.entidades[0].id;
    }
  }

  async _llamar(servicio, datos) {
    try {
      await this._hass.callService("casa_plano", servicio, datos);
      await this._cargarEstado();
      return true;
    } catch (err) {
      this._avisar(err.message || err, true);
      return false;
    }
  }

  async _cargarImagen(area) {
    if (!area || this._imgs[area]) return this._imgs[area];
    const r = await this._hass.callWS({ type: "casa_plano/imagen", area });
    if (!r.imagen) return null;
    const img = new Image();
    img.src = "data:image/png;base64," + r.imagen;
    await img.decode();
    this._imgs[area] = img;
    return img;
  }

  _dispositivosArea() {
    return this._datos.dispositivos.filter((d) => d.area === this._area);
  }

  _porEntidad(id) {
    return this._datos.dispositivos.find((d) => d.entity_id === id);
  }

  // Entidades de HA sin área y que todavía no están en el plano.
  _pendientes() {
    const h = this._hass;
    if (!h?.states) return [];
    return Object.keys(h.states)
      .filter((id) => DOMINIOS.includes(id.split(".")[0]) && !this._porEntidad(id))
      .filter((id) => {
        const ent = h.entities?.[id];
        if (ent?.platform === "casa_plano" || ent?.entity_category) return false;
        const dev = ent?.device_id ? h.devices?.[ent.device_id] : null;
        return !(ent?.area_id || dev?.area_id);
      })
      .map((id) => ({ id, nombre: h.states[id].attributes?.friendly_name || id }))
      .sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
  }

  // ------------------------------------------------------------ pintado
  _pintarTodo() {
    this._pintarEnlace();
    this._pintarAreas();
    this._pintarListas();
    this._dibujar();
    this._pintarFicha();
  }

  _pintarAreas() {
    const sel = this._el("area");
    sel.innerHTML = "";
    for (const a of this._datos.areas) {
      const o = document.createElement("option");
      o.value = a.id;
      o.textContent = a.nombre + (a.nivel ? t(` (planta ${a.nivel})`, ` (floor ${a.nivel})`) : "");
      sel.appendChild(o);
    }
    if (!this._datos.areas.length) sel.innerHTML = `<option value="">${t("Sin áreas todavía", "No areas yet")}</option>`;
    sel.value = this._area || "";
    const sinImagen = this._area && !this._datos.areas.find((a) => a.id === this._area)?.imagen;
    this._el("avisoArea").textContent = sinImagen ? t("Esta área todavía no tiene imagen.", "This area has no image yet.") : "";
    this._el("subir").disabled = !this._area && !this._datos.areas.length;
  }

  _pintarListas() {
    const ul = this._el("lista");
    const q = this._el("buscar").value.trim().toLowerCase();
    const nombre = (d) => d.nombre || this._hass?.states?.[d.entity_id]?.attributes?.friendly_name || d.entity_id;
    const ubicados = this._dispositivosArea()
      .filter((d) => !q || (nombre(d) + " " + d.entity_id).toLowerCase().includes(q))
      .sort((a, b) => nombre(a).localeCompare(nombre(b), "es"));
    const pendientes = this._pendientes().filter((p) => !q || (p.nombre + " " + p.id).toLowerCase().includes(q));
    ul.innerHTML = "";
    const item = (texto, pl, clase, onclick) => {
      const li = document.createElement("li");
      li.className = clase;
      li.innerHTML = `<span>${esc(texto)}</span><span class="pl">${esc(pl)}</span>`;
      li.onclick = onclick;
      ul.appendChild(li);
    };
    if (ubicados.length) {
      const g = document.createElement("div");
      g.className = "grupo";
      g.textContent = t(`En esta área (${ubicados.length})`, `In this area (${ubicados.length})`);
      ul.appendChild(g);
    }
    for (const d of ubicados) {
      item(nombre(d), `${Number(d.y ?? 0).toFixed(2)} m${d.orientacion != null ? " · " + d.orientacion + "°" : ""}`,
        d.entity_id === this._sel ? "sel" : "", () => { this._sel = d.entity_id; this._pendiente = null; this._pintarTodo(); });
    }
    if (pendientes.length) {
      const g = document.createElement("div");
      g.className = "grupo";
      g.textContent = t(`Sin área en HA (${pendientes.length})`, `No area in HA (${pendientes.length})`);
      ul.appendChild(g);
    }
    for (const p of pendientes) {
      item(p.nombre, p.id, p.id === this._pendiente ? "sel" : "", () => {
        if (!this._area) return this._avisar(t("Crea o elige un área primero.", "Create or pick an area first."), true);
        this._pendiente = p.id; this._sel = null;
        this._avisar(t(`Toca en la imagen dónde está «${p.nombre}». Esc cancela.`, `Tap the image where "${p.nombre}" is. Esc cancels.`));
        this._pintarTodo();
      });
    }
  }

  _pintarFicha() {
    const d = this._porEntidad(this._sel);
    this._el("ficha").hidden = !d || d.area !== this._area;
    if (!d) return;
    this._el("nombre").value = d.nombre || "";
    this._el("y").value = d.y ?? 1.2;
    this._el("ori").value = d.orientacion ?? "";
  }

  async _dibujar() {
    const c = this._el("lienzo"), ctx = c.getContext("2d");
    const area = this._datos.areas.find((a) => a.id === this._area);
    this._el("titulo").textContent = area ? `${area.nombre}${this._pendiente ? t(" · toca dónde está la entidad", " · tap where the entity is") : ""}` : t("Elige un área…", "Pick an area…");
    const img = area ? await this._cargarImagen(area.id) : null;
    if (area !== this._datos.areas.find((a) => a.id === this._area)) return; // cambió mientras se cargaba
    const W = img ? img.naturalWidth : 900, H = img ? img.naturalHeight : 600;
    c.width = W; c.height = H;
    this._vista = { W, H };
    ctx.clearRect(0, 0, W, H);
    if (img) ctx.drawImage(img, 0, 0, W, H);
    else { ctx.fillStyle = "#8a94a6"; ctx.font = "28px system-ui"; ctx.textAlign = "center"; ctx.fillText(t("Sube una imagen de planta para esta área", "Upload a floor plan image for this area"), W / 2, H / 2); }
    const r = Math.max(10, Math.round(Math.max(W, H) / 70));
    // el seleccionado al final, para que quede encima
    const lista = this._dispositivosArea().sort((a, b) => (a.entity_id === this._sel) - (b.entity_id === this._sel));
    for (const d of lista) {
      const x = d.u * W, y = d.v * H, sel = d.entity_id === this._sel, enc = d.entity_id === this._encima;
      if (d.orientacion != null) {
        const a = (d.orientacion * Math.PI) / 180, L = r * 3.5;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + Math.sin(a) * L, y - Math.cos(a) * L);
        ctx.strokeStyle = sel ? "#dc1e1e" : "#c99a1c"; ctx.lineWidth = Math.max(3, r / 3); ctx.stroke();
      }
      ctx.beginPath(); ctx.arc(x, y, sel ? r * 1.3 : enc ? r * 1.15 : r, 0, Math.PI * 2);
      ctx.fillStyle = sel ? "#dc1e1e" : "#f5c542"; ctx.fill();
      ctx.lineWidth = sel ? 4 : 2; ctx.strokeStyle = sel ? "#ffffff" : "#0b0f17"; ctx.stroke();
      // nombre solo del seleccionado y del que está bajo el puntero (con todos se pisan)
      if (sel || enc) this._etiqueta(ctx, d.nombre || d.entity_id, x, y, r, W, Math.max(16, Math.round(Math.max(W, H) / 55)));
    }
  }

  _etiqueta(ctx, texto, x, y, r, W, tam) {
    ctx.font = `${tam}px system-ui, sans-serif`;
    const w = ctx.measureText(texto).width, pad = tam * 0.35;
    const izq = x + r * 1.6 + w + pad * 2 > W;
    const tx = izq ? x - r * 1.6 - w - pad * 2 : x + r * 1.6;
    ctx.fillStyle = "rgba(255,255,255,.92)"; ctx.strokeStyle = "#dc1e1e"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.roundRect(tx, y - tam * 0.75, w + pad * 2, tam * 1.5, tam * 0.3); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#8a0000"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.fillText(texto, tx + pad, y);
    ctx.textBaseline = "alphabetic";
  }

  // ------------------------------------------------------------ interacción
  _punto(ev) {
    const r = this._el("lienzo").getBoundingClientRect();
    return { u: (ev.clientX - r.left) / r.width, v: (ev.clientY - r.top) / r.height };
  }

  _cercano(u, v) {
    if (!this._vista) return null;
    const tol = 0.03; // fracción del ancho de la imagen
    let mejor = null, dist = tol;
    for (const d of this._dispositivosArea()) {
      const k = Math.hypot(d.u - u, d.v - v);
      if (k < dist) { dist = k; mejor = d; }
    }
    return mejor;
  }

  async _pulsar(ev) {
    if (!this._vista || !this._area) return;
    const p = this._punto(ev);
    if (this._pendiente) {
      const id = this._pendiente;
      const nombre = this._hass.states[id]?.attributes?.friendly_name || id;
      this._pendiente = null;
      const previo = this._porEntidad(id);
      const ok = await this._llamar("ubicar", previo
        ? { entity_id: id, area: this._area, u: p.u, v: p.v }
        : { entity_id: id, area: this._area, u: p.u, v: p.v, y: 1.2, nombre });
      if (ok) { this._sel = id; this._avisar(t("Colocado. Arrástralo para afinar; altura y orientación abajo.", "Placed. Drag to fine-tune; height and orientation below.")); this._pintarTodo(); }
      return;
    }
    const d = this._cercano(p.u, p.v);
    if (!d) { this._sel = null; this._pintarTodo(); return; }
    this._sel = d.entity_id;
    this._arrastre = { id: d.entity_id, u: d.u, v: d.v, movido: false };
    try { this._el("lienzo").setPointerCapture(ev.pointerId); } catch { /* puntero no activo (p. ej. un clic sintético) */ }
    this._pintarTodo();
  }

  _mover(ev) {
    if (!this._arrastre) {
      // sin arrastrar: resalta y nombra el dispositivo bajo el puntero
      const p = this._punto(ev);
      const id = this._cercano(p.u, p.v)?.entity_id ?? null;
      if (id !== this._encima) { this._encima = id; this._dibujar(); }
      return;
    }
    const p = this._punto(ev);
    const d = this._porEntidad(this._arrastre.id);
    if (!d) return;
    d.u = Math.min(1, Math.max(0, p.u));
    d.v = Math.min(1, Math.max(0, p.v));
    this._arrastre.movido = true;
    this._dibujar();
  }

  async _soltar() {
    const a = this._arrastre;
    this._arrastre = null;
    if (!a || !a.movido) return;
    const d = this._porEntidad(a.id);
    await this._llamar("ubicar", { entity_id: d.entity_id, area: d.area, u: d.u, v: d.v });
  }

  async _guardarCampo(cambios) {
    const d = this._porEntidad(this._sel);
    if (!d) return;
    const datos = { entity_id: d.entity_id, area: d.area, u: d.u, v: d.v };
    if ("nombre" in cambios) datos.nombre = cambios.nombre.trim();
    if ("y" in cambios && Number.isFinite(cambios.y)) datos.y = Math.min(10, Math.max(0, cambios.y));
    if ("orientacion" in cambios) datos.orientacion = cambios.orientacion;
    await this._llamar("ubicar", datos);
  }

  async _quitar() {
    const d = this._porEntidad(this._sel);
    if (!d) return;
    if (!window.confirm(t(`¿Quitar «${d.nombre || d.entity_id}» del plano?`, `Remove "${d.nombre || d.entity_id}" from the plan?`))) return;
    if (await this._llamar("ubicar", { entity_id: d.entity_id, area: d.area, u: d.u, v: d.v, quitar: true })) this._sel = null;
    this._pintarTodo();
  }

  async _nuevaArea() {
    const id = (window.prompt(t("Identificador del área (minúsculas, números y _; por ejemplo sala2):", "Area identifier (lowercase letters, digits and _; e.g. room2):")) || "").trim();
    if (!id) return;
    if (!RE_AREA.test(id)) return this._avisar(t("El identificador solo admite minúsculas, números y _.", "The identifier only allows lowercase letters, digits and _."), true);
    const nombre = (window.prompt(t("Nombre que se verá en el panel:", "Name shown in the panel:"), id) || id).trim();
    this._area = id;
    this._avisar(t(`Área «${nombre}» creada al subir su imagen.`, `Area "${nombre}" will be created when its image is uploaded.`));
    this._pendienteArea = { id, nombre };
    this._el("archivo").click();
  }

  async _subirImagen(archivo) {
    this._el("archivo").value = "";
    if (!archivo) return;
    if (archivo.type !== "image/png") return this._avisar(t("La imagen tiene que ser PNG.", "The image must be a PNG."), true);
    if (archivo.size > TAMANO_MAX) return this._avisar(t("La imagen pasa de 8 MB.", "The image is larger than 8 MB."), true);
    const nueva = this._pendienteArea;
    this._pendienteArea = null;
    const area = nueva?.id || this._area;
    if (!area) return this._avisar(t("Crea o elige un área primero.", "Create or pick an area first."), true);
    const base64 = await new Promise((resolve, reject) => {
      const lector = new FileReader();
      lector.onload = () => resolve(String(lector.result).split(",")[1]);
      lector.onerror = () => reject(lector.error);
      lector.readAsDataURL(archivo);
    });
    const actual = this._datos.areas.find((a) => a.id === area);
    const ok = await this._llamar("subir_area", {
      area, nombre: nueva?.nombre || actual?.nombre || area, nivel: actual?.nivel ?? 0, imagen: base64,
    });
    if (ok) {
      delete this._imgs[area];
      this._area = area;
      this._avisar(t("Imagen subida.", "Image uploaded."));
      this._pintarTodo();
    }
  }

  _avisar(texto, error = false) {
    const p = this._el("estado");
    p.textContent = texto;
    p.className = error ? "ayuda aviso" : "ayuda";
  }
}

if (!customElements.get("casa-plano-panel")) customElements.define("casa-plano-panel", CasaPlanoPanel);
