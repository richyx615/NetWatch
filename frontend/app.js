// =========================================================
//  NetWatch - lógica de la página
//  Pide los datos a la API (Flask) con fetch y los dibuja.
// =========================================================

// Si la página la sirve Flask, la API está en el mismo lugar.
// Si abren el index.html con doble clic, usa el servidor local.
const API = location.protocol === "file:" ? "http://127.0.0.1:5000" : "";

let dispositivos = [];

// ------------------------------------------------ utilidades
const $ = (id) => document.getElementById(id);

function esc(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function api(ruta, opciones = {}) {
  const r = await fetch(API + ruta, {
    headers: { "Content-Type": "application/json" },
    ...opciones,
  });
  // Sin sesión (o se venció): regresamos al login
  if (r.status === 401) {
    location.href = "/login.html";
    throw new Error("Debes iniciar sesión");
  }
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.mensaje || `Error ${r.status}`);
  }
  return r.json();
}

function fechaBonita(iso, conDia = true) {
  if (!iso) return "–";
  const d = new Date(iso);
  const hora = d.toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit" });
  return conDia ? `${d.toLocaleDateString("es-MX", { day: "numeric", month: "short" })} ${hora}` : hora;
}

function hace(iso) {
  const seg = (Date.now() - new Date(iso)) / 1000;
  if (seg < 60) return "hace un momento";
  if (seg < 3600) return `hace ${Math.floor(seg / 60)} min`;
  if (seg < 86400) return `hace ${Math.floor(seg / 3600)} h`;
  return `hace ${Math.floor(seg / 86400)} días`;
}

function duracion(seg) {
  if (seg == null) return "en curso";
  const h = Math.floor(seg / 3600), m = Math.floor((seg % 3600) / 60), s = seg % 60;
  return h ? `${h} h ${m} min` : m ? `${m} min ${s} s` : `${s} s`;
}

// Ícono de la carpeta img/iconos.svg
const ic = (nombre, clase = "") => `<svg class="ic ${clase}"><use href="img/iconos.svg#${nombre}"/></svg>`;

function toast(msg, tipo = "ok") {
  const t = $("toast");
  t.className = `toast ${tipo}`;
  t.innerHTML = ic(tipo === "error" ? "alerta" : "ok") + `<span>${esc(msg)}</span>`;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), 3500);
}

// Adivina qué tipo de aparato es (según fabricante, nombre o puertos)
// y regresa el nombre de su imagen en img/dispositivos/
function tipoDispositivo(d) {
  const txt = `${d.fabricante} ${d.hostname} ${d.nombre}`.toLowerCase();
  const p = d.puertos;
  if (d.ip.endsWith(".1") || /router|tp-link|cisco|huawei|módem|modem/.test(txt)) return "router";
  if (/raspberry/.test(txt)) return "raspberry";
  if (/chromecast|tv|roku/.test(txt) || p.includes(8008)) return "tv";
  if (/espressif|hue|foco/.test(txt)) return "foco";
  if (/celular|iphone|android|mac privada/.test(txt) || p.includes(62078)) return "celular";
  if (p.includes(9100) || /impresora|printer/.test(txt)) return "impresora";
  if (/vmware|virtualbox|hyper-v|servidor|server|\bvm\b/.test(txt)) return "servidor";
  if (/laptop|macbook|esta computadora/.test(txt)) return "laptop";
  if (/desktop|pc|apple|dell|lenovo|hp/.test(txt) || p.includes(445) || p.includes(3389)) return "pc";
  return "desconocido";
}

const imagen = (d) => `<img src="img/dispositivos/${tipoDispositivo(d)}.svg" alt="">`;

const NOMBRES_PUERTOS = {
  21: "FTP", 22: "SSH", 23: "Telnet", 53: "DNS", 80: "HTTP", 135: "RPC", 139: "NetBIOS", 443: "HTTPS",
  445: "SMB", 554: "RTSP", 3389: "RDP", 8008: "Cast", 8009: "Cast", 8080: "HTTP-alt", 9100: "Impresora", 62078: "iPhone",
};

// ------------------------------------------------ tarjetas de resumen
async function cargarStats() {
  const s = await api("/stats");
  $("st-total").textContent = s.dispositivos.total;
  $("st-activos").textContent = s.dispositivos.activos;
  $("st-caidos").textContent = s.dispositivos.caidos;
  $("st-desconocidos").textContent = s.dispositivos.desconocidos;

  const d = s.dispositivos;
  $("bienvenida-estado").textContent =
    `${d.activos} de ${d.total} dispositivos activos` + (d.desconocidos ? ` · ${d.desconocidos} sin identificar` : "");

  const q = s.calidad;
  if (q) {
    const color = q.estado === "NORMAL" ? "verde" : q.estado === "ALTA" ? "amarillo" : "rojo";
    const est = $("q-estado");
    est.textContent = { NORMAL: "Normal", ALTA: "Lento", CAIDO: "Sin internet" }[q.estado];
    est.className = `estado-grande ${color}`;
    $("q-icono").className = `estado-icono ${color}`;
    $("q-icono").innerHTML = ic({ NORMAL: "wifi", ALTA: "medidor", CAIDO: "wifi-off" }[q.estado]);
    $("q-fecha").textContent = `Última medición ${hace(q.fecha)}`;
    $("q-lat").textContent = q.latencia_ms ?? "–";
    $("q-jit").textContent = q.jitter_ms ?? "–";
    $("q-perd").textContent = q.perdida_pct ?? "–";
    $("q-dns").textContent = q.dns_ms ?? "–";
  }
  $("resumen-cortes").textContent =
    `${s.cortes_24h} corte(s) en las últimas 24 h · ${duracion(s.segundos_sin_internet_24h)} sin internet`;
}

// ------------------------------------------------ dispositivos
async function cargarDispositivos() {
  dispositivos = await api("/devices");
  pintarDispositivos();
}

function pintarDispositivos() {
  const texto = $("buscar").value.trim().toLowerCase();
  const filtro = $("filtro").value;

  const lista = dispositivos.filter((d) => {
    if (filtro === "activo" && d.estado !== "activo") return false;
    if (filtro === "caido" && d.estado !== "caido") return false;
    if (filtro === "desconocido" && d.conocido) return false;
    const todo = `${d.ip} ${d.mac} ${d.nombre} ${d.hostname} ${d.fabricante}`.toLowerCase();
    return todo.includes(texto);
  });

  $("sin-dispositivos").hidden = dispositivos.length > 0;
  $("lista-dispositivos").innerHTML = lista.map((d) => `
    <button class="dispositivo ${d.estado}" data-ip="${esc(d.ip)}">
      <div class="d-imagen">
        ${imagen(d)}
        <span class="estado ${d.estado}">${d.estado === "activo" ? "Activo" : "Caído"}</span>
      </div>
      <div class="d-cuerpo">
        <div style="min-width:0">
          <div class="d-nombre">${esc(d.nombre || d.hostname || "Sin nombre")}</div>
          <div class="d-ip">${esc(d.ip)}</div>
        </div>
        <div class="d-datos">
          <span>${ic("red")} <b class="mono">${esc(d.mac || "?")}</b></span>
          <span>${ic("dispositivos")} <b>${esc(d.fabricante || "Desconocido")}</b></span>
          <span>${ic("reloj")} <b>${d.estado === "activo" ? "Visto ahora" : "Visto " + hace(d.ultima_vez)}</b></span>
        </div>
        <div class="etiquetas">
          ${d.conocido ? "" : '<span class="estado desconocido">Desconocido</span>'}
          ${d.puertos.map((p) => `<span class="chip">${p}${NOMBRES_PUERTOS[p] ? " · " + NOMBRES_PUERTOS[p] : ""}</span>`).join("")}
        </div>
      </div>
    </button>`).join("");

  if (dispositivos.length && !lista.length) {
    $("lista-dispositivos").innerHTML = '<p class="vacio">Ningún dispositivo coincide con la búsqueda.</p>';
  }
}

// ------------------------------------------------ modal de detalle
async function abrirDetalle(ip) {
  const d = dispositivos.find((x) => x.ip === ip);
  const hist = await api(`/devices/${ip}/history?limite=30`);
  const disponibilidad = hist.length
    ? Math.round((100 * hist.filter((h) => h.estado === "activo").length) / hist.length) : 0;

  $("modal-contenido").innerHTML = `
    <div class="modal-cabeza">
      ${imagen(d)}
      <div><h2>${esc(d.nombre || d.hostname || "Sin nombre")}</h2>
      <span class="d-ip">${esc(d.ip)}</span></div>
    </div>
    <div class="modal-cuerpo">
    <dl class="info-grid">
      <dt>Estado</dt><dd><span class="estado ${d.estado}">${d.estado === "activo" ? "Activo" : "Caído"}</span></dd>
      <dt>MAC</dt><dd class="mono">${esc(d.mac || "?")}</dd>
      <dt>Fabricante</dt><dd>${esc(d.fabricante)}</dd>
      <dt>Hostname</dt><dd>${esc(d.hostname || "–")}</dd>
      <dt>Puertos</dt><dd>${d.puertos.length ? d.puertos.map((p) => `${p} (${NOMBRES_PUERTOS[p] || "?"})`).join(", ") : "Ninguno abierto"}</dd>
      <dt>Latencia</dt><dd>${d.latencia_ms != null ? d.latencia_ms + " ms" : "–"}</dd>
      <dt>Primera vez</dt><dd>${fechaBonita(d.primera_vez)}</dd>
      <dt>Última vez</dt><dd>${fechaBonita(d.ultima_vez)}</dd>
    </dl>
    <span class="t-titulo">Últimos escaneos · ${disponibilidad}% disponible</span>
    <div class="linea-tiempo">
      ${hist.slice().reverse().map((h) => `<span class="${h.estado}" title="${fechaBonita(h.fecha)} · ${h.estado}"></span>`).join("")}
    </div>
    <label class="campo solo-tecnico">Nombre (alias)
      <input id="m-nombre" value="${esc(d.nombre || "")}" placeholder="Ej. Laptop de Juan">
    </label>
    <label class="check solo-tecnico"><input type="checkbox" id="m-conocido" ${d.conocido ? "checked" : ""}> Es un dispositivo conocido</label>
    <div class="modal-botones solo-tecnico">
      <button class="btn btn-peligro" id="m-borrar">${ic("basura")} Eliminar</button>
      <button class="btn btn-primario" id="m-guardar">${ic("guardar")} Guardar</button>
    </div>
    </div>`;

  $("m-guardar").onclick = async () => {
    await api(`/devices/${ip}`, {
      method: "PUT",
      body: JSON.stringify({ nombre: $("m-nombre").value, conocido: $("m-conocido").checked }),
    });
    $("modal").close();
    toast("Dispositivo actualizado");
    refrescar();
  };
  $("m-borrar").onclick = async () => {
    if (!confirm(`¿Eliminar ${ip} del inventario?`)) return;
    await api(`/devices/${ip}`, { method: "DELETE" });
    $("modal").close();
    toast("Dispositivo eliminado");
    refrescar();
  };
  $("modal").showModal();
}

// ------------------------------------------------ calidad de internet
async function cargarCalidad() {
  const [resumen, mediciones, cortes] = await Promise.all([
    api("/quality/summary?horas=24"),
    api("/quality?limite=12"),
    api("/outages"),
  ]);
  dibujarGrafica(resumen);

  $("tabla-mediciones").innerHTML = mediciones.map((m) => `
    <tr><td>${fechaBonita(m.fecha, false)}</td><td class="mono">${esc(m.destino)}</td>
    <td>${m.latencia_ms != null ? m.latencia_ms + " ms" : "–"}</td><td>${m.perdida_pct}%</td>
    <td><span class="estado ${m.estado}">${m.estado}</span></td></tr>`).join("")
    || '<tr><td colspan="5" class="t-detalle">Sin mediciones. Presiona "Medir internet".</td></tr>';

  $("tabla-cortes").innerHTML = cortes.map((c) => `
    <tr><td>${fechaBonita(c.inicio)}</td><td>${c.fin ? fechaBonita(c.fin) : "–"}</td>
    <td>${duracion(c.duracion_seg)}</td></tr>`).join("")
    || '<tr><td colspan="3" class="t-detalle">Sin cortes registrados</td></tr>';
}

// Gráfica de barras hecha a mano con SVG (sin librerías)
function dibujarGrafica(datos) {
  const cont = $("grafica");
  if (!datos.length) {
    cont.innerHTML = '<p class="vacio">Todavía no hay mediciones.</p>';
    return;
  }
  const W = 900, H = 240, izq = 40, abajo = 24, arriba = 10;
  const max = Math.max(150, ...datos.map((d) => d.latencia_ms || 0));
  const ancho = (W - izq) / datos.length;
  const y = (v) => arriba + (H - abajo - arriba) * (1 - v / max);

  let svg = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Latencia en las últimas 24 horas">`;
  // líneas guía
  for (const v of [0, 50, 100, 150].filter((v) => v <= max)) {
    svg += `<line class="eje" x1="${izq}" x2="${W}" y1="${y(v)}" y2="${y(v)}"/>
            <text class="txt" x="${izq - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  }
  datos.forEach((d, i) => {
    const x = izq + i * ancho + 1;
    const sinInternet = d.latencia_ms == null || d.perdida_pct >= 100;
    const valor = sinInternet ? max : d.latencia_ms;
    const color = sinInternet ? "var(--rojo)" : d.latencia_ms > 100 ? "var(--amarillo)" : "var(--primario)";
    svg += `<rect x="${x}" y="${y(valor)}" width="${Math.max(ancho - 2, 1)}" height="${H - abajo - y(valor)}"
              fill="${color}" opacity="${sinInternet ? 0.35 : 0.9}" rx="1.5">
              <title>${fechaBonita(d.fecha)} · ${sinInternet ? "sin internet" : d.latencia_ms + " ms"}</title></rect>`;
    if (i % Math.ceil(datos.length / 8) === 0) {
      svg += `<text class="txt" x="${x}" y="${H - 6}">${fechaBonita(d.fecha, false)}</text>`;
    }
  });
  cont.innerHTML = svg + "</svg>";
}

// ------------------------------------------------ alertas
// tipo de alerta -> [ícono, color]
const ICONOS_ALERTA = {
  nuevo: ["nuevo", "amarillo"], caido: ["alerta", "rojo"], regreso: ["ok", "verde"],
  corte: ["wifi-off", "rojo"], restablecido: ["wifi", "verde"], latencia: ["medidor", "amarillo"],
};

async function cargarAlertas() {
  const alertas = await api("/alerts?limite=50");
  const recientes = alertas.filter((a) => Date.now() - new Date(a.fecha) < 86400000).length;
  $("n-alertas").textContent = recientes || "";
  $("lista-alertas").innerHTML = alertas.map((a) => {
    const [nombre, color] = ICONOS_ALERTA[a.tipo] || ["campana", ""];
    return `
    <li><span class="a-icono ${color}">${ic(nombre)}</span>
      <div><div>${esc(a.mensaje)}</div><div class="a-fecha">${fechaBonita(a.fecha)} · ${hace(a.fecha)}</div></div></li>`;
  }).join("")
    || '<li class="t-detalle">Sin alertas.</li>';
}

// ------------------------------------------------ botones
async function conBoton(boton, textoCargando, accion) {
  const original = boton.innerHTML;
  boton.disabled = true;
  boton.innerHTML = ic("cargando", "girando") + `<span>${textoCargando}</span>`;
  try {
    await accion();
  } catch (e) {
    toast(e.message, "error");
  } finally {
    boton.disabled = false;
    boton.innerHTML = original;
  }
}

let redActual = "la red local";

$("btn-escanear").onclick = () => {
  const ok = confirm(
    `Vas a escanear ${redActual}.\n\n` +
    "Solo hazlo en tu propia red o con permiso del administrador " +
    "(NO en la red de la escuela sin avisar).\n\n¿Continuar?"
  );
  if (ok) escanear();
};

const escanear = () => conBoton($("btn-escanear"), "Escaneando…", async () => {
  const r = await api("/scan", { method: "POST", body: "{}" });
  toast(`${r.encontrados} dispositivos en ${r.red} (${r.nuevos.length} nuevos, ${r.caidos.length} caídos)`);
  await refrescar();
});

$("btn-medir").onclick = () => conBoton($("btn-medir"), "Midiendo…", async () => {
  const r = await api("/quality/run", { method: "POST" });
  toast(`Internet: ${r.estado_general} · ${r.latencia_promedio_ms ?? "–"} ms`);
  await refrescar();
});

$("buscar").oninput = pintarDispositivos;
$("filtro").onchange = pintarDispositivos;
$("lista-dispositivos").onclick = (e) => {
  const tarjeta = e.target.closest(".dispositivo");
  if (tarjeta) abrirDetalle(tarjeta.dataset.ip);
};

// Pestañas del menú lateral (cambian la vista y el título de arriba)
const TITULOS = {
  dispositivos: ["Dispositivos", "Todo lo que está conectado a tu red"],
  calidad: ["Calidad de internet", "Latencia, jitter, pérdida de paquetes y DNS"],
  alertas: ["Alertas", "Dispositivos nuevos, caídas y cortes de internet"],
  solicitudes: ["Solicitudes", "Aprueba o rechaza a quién puede entrar"],
};

document.querySelectorAll(".tab").forEach((tab) => {
  tab.onclick = () => {
    const vista = tab.dataset.vista;
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("activa", t === tab));
    document.querySelectorAll(".vista").forEach((v) => (v.hidden = v.id !== `vista-${vista}`));
    document.querySelector(".bienvenida").hidden = vista !== "dispositivos";
    [$("titulo-vista").textContent, $("subtitulo-vista").textContent] = TITULOS[vista];
  };
});

// ------------------------------------------------ solicitudes (solo admin)
let esAdmin = false;
let miId = null;
let listaUsuarios = [];

const boton = (accion, id, clase, icono, texto) =>
  `<button class="btn btn-chico ${clase}" data-accion="${accion}" data-id="${id}">${ic(icono)} ${texto}</button>`;

// Botones de cada usuario según su estado
function botonesUsuario(u) {
  if (u.rol === "admin") return "";
  const b = [];
  if (u.estado === "aprobado") {
    // Selector para cambiar entre Técnico y Usuario
    b.push(`<select class="selector-rango" data-id="${u.id}" aria-label="Rango de ${esc(u.nombre)}">
      <option value="tecnico" ${u.rol === "tecnico" ? "selected" : ""}>Técnico</option>
      <option value="usuario" ${u.rol === "usuario" ? "selected" : ""}>Usuario</option>
    </select>`);
    b.push(boton("admin", u.id, "btn-dar-admin", "alerta", "DAR ADMIN"));
    b.push(boton("rechazar", u.id, "btn-rechazar", "x", "Quitar acceso"));
  }
  if (u.estado === "pendiente") {
    b.push(boton("aprobar", u.id, "btn-aprobar", "check", "Aprobar"));
    b.push(boton("rechazar", u.id, "btn-rechazar", "x", "Rechazar"));
  }
  if (u.estado === "rechazado") {
    b.push(boton("aprobar", u.id, "btn-aprobar", "check", "Aprobar"));
    b.push(boton("borrar", u.id, "btn-borrar", "basura", "Borrar"));
  }
  return `<div class="acciones-fila">${b.join("")}</div>`;
}

// Nombre con su avatar (la inicial)
const persona = (u) =>
  `<span class="persona"><span class="avatar">${esc(u.nombre.trim().charAt(0).toUpperCase())}</span>${esc(u.nombre)}` +
  `${u.id === miId ? ' <span class="chip">Tú</span>' : ""}</span>`;

// Jerarquía: 1 = Administrador, 2 = Técnico, 3 = Usuario
const RANGOS = {
  admin: { nivel: 1, nombre: "Administrador", icono: "corona" },
  tecnico: { nivel: 2, nombre: "Técnico", icono: "llave" },
  usuario: { nivel: 3, nombre: "Usuario", icono: "ojo" },
};
const rango = (u) => {
  const r = RANGOS[u.rol] || RANGOS.usuario;
  return `<span class="rango ${u.rol}">${ic(r.icono)} Nivel ${r.nivel} · ${r.nombre}</span>`;
};

function filaUsuario(u) {
  return `<tr><td>${persona(u)}</td><td>${esc(u.correo)}</td><td>${rango(u)}</td>
    <td><span class="estado ${u.estado}">${u.estado}</span></td><td>${botonesUsuario(u)}</td></tr>`;
}

// Fila que separa los grupos de la tabla
const separador = (icono, titulo, detalle, n) =>
  `<tr class="fila-grupo"><td colspan="5">${ic(icono)} <b>${titulo}</b> <span class="t-detalle">· ${detalle} · ${n}</span></td></tr>`;

async function cargarSolicitudes() {
  if (!esAdmin) return;
  const usuarios = await api("/admin/usuarios");
  listaUsuarios = usuarios;
  const pendientes = usuarios.filter((u) => u.estado === "pendiente");
  $("n-solicitudes").textContent = pendientes.length || "";

  $("tabla-pendientes").innerHTML = pendientes.map((u) => `
    <tr><td>${persona(u)}</td><td>${esc(u.correo)}</td><td>${fechaBonita(u.creado)}</td><td>${botonesUsuario(u)}</td></tr>`).join("")
    || '<tr><td colspan="4" class="t-detalle">No hay solicitudes pendientes</td></tr>';

  // Tabla separada por jerarquía: Administradores, Técnicos y Usuarios
  const grupo = (rol, detalle) => {
    const lista = usuarios.filter((u) => (RANGOS[u.rol] ? u.rol : "usuario") === rol);
    const r = RANGOS[rol];
    return separador(r.icono, `Nivel ${r.nivel} · ${r.nombre}${rol === "admin" ? "es" : "s"}`, detalle, lista.length) +
      (lista.map(filaUsuario).join("") || '<tr><td colspan="5" class="t-detalle">Nadie con este rango</td></tr>');
  };
  $("tabla-usuarios").innerHTML =
    grupo("admin", "control total: usuarios, red y dispositivos") +
    grupo("tecnico", "pueden escanear, medir y editar dispositivos") +
    grupo("usuario", "solo pueden ver");
}

// Cambiar el rango con el selector (Técnico / Usuario)
$("vista-solicitudes").onchange = async (e) => {
  const sel = e.target.closest(".selector-rango");
  if (!sel) return;
  sel.disabled = true;
  try {
    const r = await api(`/admin/usuarios/${sel.dataset.id}/rol`, { method: "PUT", body: JSON.stringify({ rol: sel.value }) });
    toast(r.mensaje);
  } catch (err) {
    toast(err.message, "error");
  }
  await cargarSolicitudes();
};

// Ventana para confirmar acciones importantes. Regresa true si le dan "Sí".
function confirmar({ icono, titulo, texto, textoBoton, peligro }) {
  const d = $("confirmar");
  $("confirmar-contenido").innerHTML = `
    <span class="confirmar-icono ${peligro ? "rojo" : ""}">${ic(icono)}</span>
    <h2>${titulo}</h2>
    <p>${texto}</p>
    <div class="modal-botones">
      <button class="btn" value="no">Cancelar</button>
      <button class="btn ${peligro ? "btn-peligro-lleno" : "btn-primario"}" value="si">${ic(icono)} ${textoBoton}</button>
    </div>`;
  d.showModal();
  return new Promise((ok) => d.addEventListener("close", () => ok(d.returnValue === "si"), { once: true }));
}

// Clic en Aprobar / Rechazar / Borrar / DAR ADMIN (en cualquiera de las dos tablas)
$("vista-solicitudes").onclick = async (e) => {
  const b = e.target.closest("[data-accion]");
  if (!b) return;
  const accion = b.dataset.accion;
  const u = listaUsuarios.find((x) => x.id === Number(b.dataset.id));
  const nombre = esc(u ? u.nombre : "este usuario");

  if (accion === "admin") {
    const si = await confirmar({
      icono: "alerta", peligro: true, textoBoton: "Sí, DAR ADMIN",
      titulo: `¿Darle admin a ${nombre}?`,
      texto: `${nombre} va a tener <b>control total</b>: podrá aprobar, rechazar y borrar cuentas, y darle admin a otros. ` +
             "Esto no se puede quitar desde la página.",
    });
    if (!si) return;
  }
  if (accion === "borrar") {
    const si = await confirmar({
      icono: "basura", peligro: true, textoBoton: "Sí, borrar",
      titulo: `¿Borrar la cuenta de ${nombre}?`,
      texto: "Se elimina para siempre. Si quiere volver a entrar, tendrá que registrarse otra vez.",
    });
    if (!si) return;
  }

  b.disabled = true;
  try {
    const r = accion === "borrar"
      ? await api(`/admin/usuarios/${b.dataset.id}`, { method: "DELETE" })
      : await api(`/admin/usuarios/${b.dataset.id}/${accion}`, { method: "PUT" });
    toast(r.mensaje);
    await cargarSolicitudes();
  } catch (err) {
    toast(err.message, "error");
    b.disabled = false;
  }
};

// ------------------------------------------------ arranque
async function refrescar() {
  try {
    await Promise.all([cargarStats(), cargarDispositivos(), cargarCalidad(), cargarAlertas(), cargarSolicitudes()]);
    $("aviso-api").hidden = true;
  } catch (e) {
    console.error(e);
    $("aviso-api").hidden = false;
  }
}

// Usuario con sesión iniciada
api("/auth/me").then((u) => {
  $("nombre-usuario").textContent = u.nombre;
  $("avatar").textContent = u.nombre.trim().charAt(0).toUpperCase();
  $("saludo").textContent = `Hola, ${u.nombre.split(" ")[0]}`;
  const r = RANGOS[u.rol] || RANGOS.usuario;
  $("rol-usuario").textContent = `${r.nombre} · Nivel ${r.nivel}`;
  // El rango Usuario solo puede ver: escondemos escanear, medir y editar
  document.body.classList.toggle("solo-ver", u.rol === "usuario");
  // Solo el admin ve la pestaña de solicitudes (y la API también lo revisa)
  esAdmin = u.rol === "admin";
  miId = u.id;
  $("tab-solicitudes").hidden = !esAdmin;
  cargarSolicitudes().catch(() => {});
}).catch(() => {});

$("btn-salir").onclick = async () => {
  await fetch(API + "/auth/logout", { method: "POST" });
  location.href = "/login.html";
};

api("/api").then((i) => {
  redActual = `la red ${i.red_detectada}`;
  $("red-info").textContent = `Red ${i.red_detectada} · esta PC: ${i.mi_ip}`;
}).catch(() => {});
refrescar();
setInterval(refrescar, 30000); // se actualiza sola cada 30 s
