// =========================================================
//  NetWatch - login y registro
//  Manda los datos a la API (/auth/login y /auth/register).
//  Flask guarda la sesión en una cookie y luego nos manda al dashboard.
// =========================================================
const $ = (id) => document.getElementById(id);

function mostrarMensaje(texto, tipo = "error") {
  const m = $("mensaje");
  m.textContent = texto;
  m.className = `auth-mensaje ${tipo}`;
  m.hidden = false;
}

// Cambiar entre "Iniciar sesión" y "Crear cuenta"
function mostrarFormulario(cual) {
  $("form-login").hidden = cual !== "login";
  $("form-registro").hidden = cual !== "registro";
  document.querySelectorAll(".auth-tab").forEach((t) => t.classList.toggle("activa", t.dataset.form === cual));
  $("mensaje").hidden = true;
  (cual === "login" ? $("login-correo") : $("reg-nombre")).focus();
}

document.querySelectorAll(".auth-tab").forEach((t) => (t.onclick = () => mostrarFormulario(t.dataset.form)));
document.querySelectorAll("[data-ir]").forEach((a) => (a.onclick = (e) => {
  e.preventDefault();
  mostrarFormulario(a.dataset.ir);
}));

// Envía JSON a la API y regresa {ok, datos}
async function enviar(ruta, cuerpo) {
  const r = await fetch(ruta, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cuerpo),
  });
  const datos = await r.json().catch(() => ({}));
  if (r.status === 404) {
    datos.mensaje = "El servidor no tiene el login todavía. Reinícialo: Ctrl + C y luego python app.py";
  } else if (!r.ok && !datos.mensaje) {
    datos.mensaje = `Error del servidor (${r.status}). Revisa la terminal donde corre python app.py`;
  }
  return { ok: r.ok, datos };
}

async function conBoton(form, accion) {
  const boton = form.querySelector("button[type=submit]");
  boton.disabled = true;
  try {
    await accion();
  } catch {
    mostrarMensaje("No se pudo conectar con el servidor. ¿Está corriendo python app.py?");
  } finally {
    boton.disabled = false;
  }
}

// ------------------------------------------------ LOGIN
$("form-login").onsubmit = (e) => {
  e.preventDefault();
  const correo = $("login-correo").value.trim();
  const password = $("login-password").value;
  if (!correo || !password) return mostrarMensaje("Escribe tu correo y contraseña");

  conBoton(e.target, async () => {
    const { ok, datos } = await enviar("/auth/login", { correo, password });
    if (!ok) return mostrarMensaje(datos.mensaje || "No se pudo iniciar sesión");
    location.href = "/";
  });
};

// ------------------------------------------------ REGISTRO
$("form-registro").onsubmit = (e) => {
  e.preventDefault();
  const nombre = $("reg-nombre").value.trim();
  const correo = $("reg-correo").value.trim();
  const password = $("reg-password").value;
  const password2 = $("reg-password2").value;

  // Validaciones antes de mandar (la API también valida)
  if (!nombre || !correo || !password) return mostrarMensaje("Llena todos los campos");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(correo)) return mostrarMensaje("El correo no es válido");
  if (password.length < 8) return mostrarMensaje("La contraseña debe tener al menos 8 caracteres");
  if (password !== password2) return mostrarMensaje("Las contraseñas no coinciden");

  conBoton(e.target, async () => {
    const { ok, datos } = await enviar("/auth/register", { nombre, correo, password });
    if (!ok) return mostrarMensaje(datos.mensaje || "No se pudo crear la cuenta");

    // El primer usuario es el administrador y entra directo
    if (datos.usuario && datos.usuario.estado === "aprobado") {
      mostrarMensaje("Cuenta de administrador creada. Entrando…", "exito");
      setTimeout(() => (location.href = "/"), 600);
      return;
    }

    // Los demás quedan pendientes: los regresamos al login con un aviso
    e.target.reset();
    mostrarFormulario("login");
    $("login-correo").value = correo;
    mostrarMensaje("✅ Solicitud enviada. Podrás entrar cuando el administrador apruebe tu cuenta.", "exito");
  });
};

// Si ya tiene sesión, lo mandamos directo al dashboard
fetch("/auth/me").then((r) => { if (r.ok) location.href = "/"; }).catch(() => {});
