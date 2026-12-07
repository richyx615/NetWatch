"""
NetWatch - API REST con Flask + MySQL

Antes de arrancar: prender MySQL en el panel de XAMPP.
Arrancar (dentro de la carpeta backend):
    python app.py

  Página web:  http://127.0.0.1:5000
  Probar API:  Insomnia -> importar insomnia/NetWatch_Insomnia.json
"""
#Importar las librerias
import re
import sys

import pymysql
from flask import Flask, jsonify, redirect, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

import database
import medidor
import scanner
from config import CARPETA_PROYECTO, SECRET_KEY

CARPETA_WEB = CARPETA_PROYECTO / "frontend"

#Definir la aplicacion principal (también sirve la página web)
app = Flask(__name__, static_folder=str(CARPETA_WEB), static_url_path="")
app.secret_key = SECRET_KEY                      # firma la cookie de la sesión
app.config["SESSION_COOKIE_HTTPONLY"] = True     # JavaScript no puede leer la cookie
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

#Rutas que se pueden usar SIN haber iniciado sesión
RUTAS_PUBLICAS = ("/", "/auth/login", "/auth/register", "/auth/logout", "/auth/me")


#Antes de cada petición revisamos que el usuario haya iniciado sesión
@app.before_request
def verificar_sesion():
    if request.method == "OPTIONS" or request.path in RUTAS_PUBLICAS:
        return None
    if request.endpoint == "static":  # html, css y js de la página
        return None
    if "usuario_id" not in session:
        return jsonify({"mensaje": "Debes iniciar sesión"}), 401

    #Revisamos en la base que la cuenta siga aprobada (el admin pudo quitarle el acceso)
    usuario = database.consultar_uno("SELECT rol, estado FROM usuarios WHERE id = %s", (session["usuario_id"],))
    if not usuario or usuario["estado"] != "aprobado":
        session.clear()
        return jsonify({"mensaje": "Tu cuenta ya no tiene acceso"}), 401

    #Las rutas /admin/... son solo para el administrador
    if request.path.startswith("/admin/") and usuario["rol"] != "admin":
        return jsonify({"mensaje": "Solo el administrador puede hacer esto"}), 403

    #Escanear, medir y editar dispositivos: solo Técnico o Administrador.
    #El rango Usuario solo puede ver (peticiones GET).
    if necesita_tecnico() and usuario["rol"] not in ("admin", "tecnico"):
        return jsonify({"mensaje": "Tu rango (Usuario) solo permite ver. Pídele a un administrador el rango Técnico."}), 403
    return None


#Jerarquía de rangos: admin (Nivel 1) > tecnico (Nivel 2) > usuario (Nivel 3)
def necesita_tecnico():
    """True si la petición cambia algo de la red: escanear, medir o editar/borrar dispositivos."""
    if request.method == "POST" and request.path in ("/scan", "/quality/run"):
        return True
    return request.method in ("PUT", "DELETE") and request.path.startswith("/devices/")


#Permitir que la página o Insomnia consulten la API desde otro lado (CORS)
@app.after_request
def permitir_cors(respuesta):
    respuesta.headers["Access-Control-Allow-Origin"] = "*"
    respuesta.headers["Access-Control-Allow-Headers"] = "Content-Type"
    respuesta.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return respuesta


#Si MySQL está apagado, regresamos un mensaje claro
@app.errorhandler(pymysql.err.OperationalError)
def error_mysql(e):
    return jsonify({"mensaje": "No hay conexión con MySQL. Préndelo en XAMPP.", "detalle": str(e)}), 503


def formatear(dispositivo):
    """Convierte el texto '22,80' de la BD en lista [22, 80] y conocido en True/False."""
    puertos = dispositivo.get("puertos") or ""
    dispositivo["puertos"] = [int(p) for p in puertos.split(",") if p]
    dispositivo["conocido"] = bool(dispositivo["conocido"])
    return dispositivo


def buscar_dispositivo(ip):
    return database.consultar_uno("SELECT * FROM dispositivos WHERE ip = %s", (ip,))


# ============================================================ LOGIN / REGISTRO
def datos_usuario(usuario):
    """Lo que regresamos del usuario (nunca el hash de la contraseña)."""
    return {
        "id": usuario["id"],
        "nombre": usuario["nombre"],
        "correo": usuario["correo"],
        "rol": usuario["rol"],
        "estado": usuario["estado"],
    }


def hay_admin():
    return database.consultar_uno("SELECT id FROM usuarios WHERE rol = 'admin' LIMIT 1") is not None


def asegurar_admin():
    """Si ya hay usuarios pero ningún admin (base de una versión anterior),
    el usuario más antiguo se vuelve administrador."""
    if not hay_admin():
        primero = database.consultar_uno("SELECT id, correo FROM usuarios ORDER BY id LIMIT 1")
        if primero:
            database.ejecutar(
                "UPDATE usuarios SET rol = 'admin', estado = 'aprobado', revisado = %s WHERE id = %s",
                (database.ahora(), primero["id"]),
            )
            print(f"[ADMIN] {primero['correo']} ahora es el administrador")


@app.route("/auth/register", methods=["POST"])
def registrarUsuario():
    #Recibir los datos de Insomnia o de la página: Body -> JSON
    datos = request.get_json(silent=True) or {}
    nombre = (datos.get("nombre") or "").strip()
    correo = (datos.get("correo") or "").strip().lower()
    password = datos.get("password") or ""

    #Validando datos
    if not nombre or not correo or not password:
        return jsonify({"mensaje": "Debes enviar nombre, correo y password"}), 400
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
        return jsonify({"mensaje": "El correo no es válido"}), 400
    if len(password) < 8:
        return jsonify({"mensaje": "La contraseña debe tener al menos 8 caracteres"}), 400
    if database.consultar_uno("SELECT id FROM usuarios WHERE correo = %s", (correo,)):
        return jsonify({"mensaje": "Ya existe una cuenta con ese correo"}), 409

    #El PRIMER usuario del sistema es el administrador y entra directo.
    #Todos los demás quedan "pendientes" hasta que el admin los apruebe.
    es_primero = not hay_admin()
    rol = "admin" if es_primero else "usuario"
    estado = "aprobado" if es_primero else "pendiente"

    #Guardamos el hash de la contraseña, no la contraseña
    nuevo_id = database.ejecutar(
        """INSERT INTO usuarios (nombre, correo, password_hash, rol, estado, creado, revisado)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (nombre, correo, generate_password_hash(password), rol, estado, database.ahora(),
         database.ahora() if es_primero else None),
    )
    usuario = {"id": nuevo_id, "nombre": nombre, "correo": correo, "rol": rol, "estado": estado}

    if es_primero:
        session.clear()
        session["usuario_id"] = nuevo_id
        return jsonify({"mensaje": "Cuenta de administrador creada", "usuario": usuario}), 201

    return jsonify({
        "mensaje": "Solicitud enviada. Un administrador debe aprobar tu cuenta para que puedas entrar.",
        "usuario": usuario,
    }), 201


@app.route("/auth/login", methods=["POST"])
def iniciarSesion():
    datos = request.get_json(silent=True) or {}
    correo = (datos.get("correo") or "").strip().lower()
    password = datos.get("password") or ""

    if not correo or not password:
        return jsonify({"mensaje": "Debes enviar correo y password"}), 400

    usuario = database.consultar_uno("SELECT * FROM usuarios WHERE correo = %s", (correo,))
    #Mismo mensaje si no existe el correo o si la contraseña está mal (más seguro)
    if not usuario or not check_password_hash(usuario["password_hash"], password):
        return jsonify({"mensaje": "Correo o contraseña incorrectos"}), 401

    #La contraseña es correcta, pero ¿el admin ya aprobó la cuenta?
    if usuario["estado"] == "pendiente":
        return jsonify({"mensaje": "Tu cuenta está pendiente de aprobación por el administrador"}), 403
    if usuario["estado"] == "rechazado":
        return jsonify({"mensaje": "Tu solicitud de acceso fue rechazada por el administrador"}), 403

    database.ejecutar("UPDATE usuarios SET ultimo_login = %s WHERE id = %s", (database.ahora(), usuario["id"]))
    session.clear()
    session["usuario_id"] = usuario["id"]
    session["nombre"] = usuario["nombre"]
    return jsonify({"mensaje": f"Bienvenido, {usuario['nombre']}", "usuario": datos_usuario(usuario)}), 200


@app.route("/auth/logout", methods=["POST"])
def cerrarSesion():
    session.clear()
    return jsonify({"mensaje": "Sesión cerrada"}), 200


@app.route("/auth/me", methods=["GET"])
def usuarioActual():
    """¿Quién tiene la sesión iniciada?"""
    if "usuario_id" not in session:
        return jsonify({"mensaje": "No has iniciado sesión"}), 401
    usuario = database.consultar_uno("SELECT * FROM usuarios WHERE id = %s", (session["usuario_id"],))
    if not usuario or usuario["estado"] != "aprobado":  # se borró o le quitaron el acceso
        session.clear()
        return jsonify({"mensaje": "No has iniciado sesión"}), 401
    return jsonify(datos_usuario(usuario))


# ======================================================= ADMINISTRADOR
#(verificar_sesion ya revisó que quien llama aquí sea admin)
@app.route("/admin/usuarios", methods=["GET"])
def listarUsuarios():
    """Todos los usuarios, o filtrados: /admin/usuarios?estado=pendiente"""
    estado = request.args.get("estado")
    sql = "SELECT id, nombre, correo, rol, estado, creado, revisado, ultimo_login FROM usuarios"
    if estado:
        usuarios = database.consultar(sql + " WHERE estado = %s ORDER BY creado", (estado,))
    else:
        usuarios = database.consultar(sql + " ORDER BY FIELD(estado, 'pendiente', 'aprobado', 'rechazado'), creado")
    return jsonify(usuarios)


def cambiar_estado(id, nuevo_estado):
    usuario = database.consultar_uno("SELECT * FROM usuarios WHERE id = %s", (id,))
    if not usuario:
        return jsonify({"mensaje": "Usuario no encontrado"}), 404
    if usuario["rol"] == "admin":
        return jsonify({"mensaje": "No se puede cambiar el acceso de un administrador"}), 400

    database.ejecutar(
        "UPDATE usuarios SET estado = %s, revisado = %s WHERE id = %s",
        (nuevo_estado, database.ahora(), id),
    )
    usuario["estado"] = nuevo_estado
    texto = "aprobada" if nuevo_estado == "aprobado" else "rechazada"
    return jsonify({"mensaje": f"Cuenta de {usuario['nombre']} {texto}", "usuario": datos_usuario(usuario)}), 200


# PUT: aceptar una solicitud (o devolverle el acceso a alguien rechazado)
@app.route("/admin/usuarios/<int:id>/aprobar", methods=["PUT"])
def aprobarUsuario(id):
    return cambiar_estado(id, "aprobado")


# PUT: denegar una solicitud (o quitarle el acceso a alguien aprobado)
@app.route("/admin/usuarios/<int:id>/rechazar", methods=["PUT"])
def rechazarUsuario(id):
    return cambiar_estado(id, "rechazado")


# PUT: cambiar el rango entre Técnico y Usuario. Body: {"rol": "tecnico"} o {"rol": "usuario"}
# (Para volverlo administrador se usa /admin, que pide confirmación en la página)
@app.route("/admin/usuarios/<int:id>/rol", methods=["PUT"])
def cambiarRango(id):
    datos = request.get_json(silent=True) or {}
    rol = datos.get("rol")
    if rol not in ("tecnico", "usuario"):
        return jsonify({"mensaje": "El rango debe ser 'tecnico' o 'usuario'"}), 400

    usuario = database.consultar_uno("SELECT * FROM usuarios WHERE id = %s", (id,))
    if not usuario:
        return jsonify({"mensaje": "Usuario no encontrado"}), 404
    if usuario["rol"] == "admin":
        return jsonify({"mensaje": "No se puede cambiar el rango de un administrador"}), 400

    database.ejecutar("UPDATE usuarios SET rol = %s, revisado = %s WHERE id = %s", (rol, database.ahora(), id))
    usuario["rol"] = rol
    nombre_rango = "Técnico" if rol == "tecnico" else "Usuario"
    return jsonify({"mensaje": f"{usuario['nombre']} ahora es {nombre_rango}", "usuario": datos_usuario(usuario)}), 200


# PUT: volver administrador a un usuario (solo si ya está aprobado)
@app.route("/admin/usuarios/<int:id>/admin", methods=["PUT"])
def hacerAdmin(id):
    usuario = database.consultar_uno("SELECT * FROM usuarios WHERE id = %s", (id,))
    if not usuario:
        return jsonify({"mensaje": "Usuario no encontrado"}), 404
    if usuario["rol"] == "admin":
        return jsonify({"mensaje": f"{usuario['nombre']} ya es administrador"}), 400
    if usuario["estado"] != "aprobado":
        return jsonify({"mensaje": "Primero aprueba la cuenta antes de darle admin"}), 400

    database.ejecutar(
        "UPDATE usuarios SET rol = 'admin', revisado = %s WHERE id = %s",
        (database.ahora(), id),
    )
    usuario["rol"] = "admin"
    return jsonify({"mensaje": f"{usuario['nombre']} ahora es administrador", "usuario": datos_usuario(usuario)}), 200


@app.route("/admin/usuarios/<int:id>", methods=["DELETE"])
def eliminarUsuario(id):
    usuario = database.consultar_uno("SELECT * FROM usuarios WHERE id = %s", (id,))
    if not usuario:
        return jsonify({"mensaje": "Usuario no encontrado"}), 404
    if usuario["rol"] == "admin":
        return jsonify({"mensaje": "No se puede eliminar a un administrador"}), 400
    database.ejecutar("DELETE FROM usuarios WHERE id = %s", (id,))
    return jsonify({"mensaje": f"Usuario {usuario['nombre']} eliminado"}), 200


# =============================================================== GENERAL
@app.route("/")
def pantallaPrincipal():
    #Si no ha iniciado sesión, lo mandamos al login
    if "usuario_id" not in session:
        return redirect("/login.html")
    return send_from_directory(CARPETA_WEB, "index.html")


@app.route("/api", methods=["GET"])
def info():
    red, mi_ip = scanner.red_local()
    return jsonify({"proyecto": "NetWatch", "version": "2.0", "mi_ip": mi_ip, "red_detectada": red})


@app.route("/stats", methods=["GET"])
def estadisticas():
    """Números para las tarjetas del dashboard."""
    conteo = database.consultar_uno(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(estado = 'activo'), 0) AS activos,
                  COALESCE(SUM(estado = 'caido'), 0)  AS caidos,
                  COALESCE(SUM(conocido = 0), 0)      AS desconocidos
           FROM dispositivos"""
    )

    calidad = None
    ultima = database.consultar_uno("SELECT MAX(fecha) AS f FROM mediciones")["f"]
    if ultima:
        calidad = database.consultar_uno(
            """SELECT ROUND(AVG(latencia_ms), 1) AS latencia_ms, ROUND(AVG(jitter_ms), 1) AS jitter_ms,
                      ROUND(AVG(perdida_pct), 1) AS perdida_pct, MAX(dns_ms) AS dns_ms, MAX(fecha) AS fecha
               FROM mediciones WHERE fecha = %s""",
            (ultima,),
        )
        if calidad["perdida_pct"] >= 100:
            calidad["estado"] = "CAIDO"
        else:
            calidad["estado"] = medidor.calcular_estado(calidad["latencia_ms"], 0)

    cortes = database.consultar_uno(
        """SELECT COUNT(*) AS n, COALESCE(SUM(duracion_seg), 0) AS seg
           FROM cortes WHERE inicio >= NOW() - INTERVAL 1 DAY"""
    )
    return jsonify({
        "dispositivos": conteo,
        "calidad": calidad,
        "cortes_24h": cortes["n"],
        "segundos_sin_internet_24h": cortes["seg"],
    })


# ========================================================== DISPOSITIVOS
@app.route("/devices", methods=["GET"])
def obtenerDispositivos():
    """Filtros opcionales: /devices?estado=activo   ?conocido=false   ?q=texto"""
    sql = "SELECT * FROM dispositivos WHERE 1=1"
    parametros = []

    estado = request.args.get("estado")
    conocido = request.args.get("conocido")
    texto = request.args.get("q")

    if estado:
        sql += " AND estado = %s"
        parametros.append(estado)
    if conocido is not None:
        sql += " AND conocido = %s"
        parametros.append(1 if conocido.lower() in ("true", "1", "si") else 0)
    if texto:
        sql += " AND (ip LIKE %s OR mac LIKE %s OR fabricante LIKE %s OR hostname LIKE %s OR nombre LIKE %s)"
        parametros += [f"%{texto}%"] * 5

    dispositivos = database.consultar(sql, parametros)
    #Ordenar por IP de verdad (192.168.1.2 antes que 192.168.1.10)
    dispositivos.sort(key=lambda d: tuple(int(x) for x in d["ip"].split(".")))
    return jsonify([formatear(d) for d in dispositivos])


@app.route("/devices/<ip>", methods=["GET"])
def obtenerDispositivo(ip):
    dispositivo = buscar_dispositivo(ip)
    if dispositivo:
        return jsonify(formatear(dispositivo))
    return jsonify({"mensaje": "Dispositivo no encontrado"}), 404


# PUT: ponerle nombre o marcarlo como conocido
@app.route("/devices/<ip>", methods=["PUT"])
def actualizarDispositivo(ip):
    #Recibir los datos de Insomnia: PUT -> Body -> JSON
    datos = request.get_json(silent=True)

    #Validando datos
    if not datos or ("nombre" not in datos and "conocido" not in datos):
        return jsonify({"mensaje": "Debes enviar nombre y/o conocido"}), 400
    if not buscar_dispositivo(ip):
        return jsonify({"mensaje": "Dispositivo no encontrado"}), 404

    if "nombre" in datos:
        nombre = (datos["nombre"] or "").strip() or None
        database.ejecutar("UPDATE dispositivos SET nombre = %s WHERE ip = %s", (nombre, ip))
    if "conocido" in datos:
        database.ejecutar("UPDATE dispositivos SET conocido = %s WHERE ip = %s", (1 if datos["conocido"] else 0, ip))

    return jsonify({
        "mensaje": "Dispositivo modificado",
        "dispositivo": formatear(buscar_dispositivo(ip)),
    }), 200


@app.route("/devices/<ip>", methods=["DELETE"])
def eliminarDispositivo(ip):
    if not buscar_dispositivo(ip):
        return jsonify({"mensaje": "Dispositivo no encontrado"}), 404
    database.ejecutar("DELETE FROM dispositivos WHERE ip = %s", (ip,))
    database.ejecutar("DELETE FROM historial_dispositivos WHERE ip = %s", (ip,))
    return jsonify({"mensaje": "Dispositivo eliminado correctamente"}), 200


@app.route("/devices/<ip>/history", methods=["GET"])
def historialDispositivo(ip):
    if not buscar_dispositivo(ip):
        return jsonify({"mensaje": "Dispositivo no encontrado"}), 404
    limite = request.args.get("limite", 50, type=int)
    historial = database.consultar(
        """SELECT estado, latencia_ms, fecha FROM historial_dispositivos
           WHERE ip = %s ORDER BY fecha DESC LIMIT %s""",
        (ip, limite),
    )
    return jsonify(historial)


# POST: escanear la red ahora mismo (tarda ~5-15 segundos)
@app.route("/scan", methods=["POST"])
def escanearRed():
    datos = request.get_json(silent=True) or {}
    try:
        resumen = scanner.escanear_y_guardar(datos.get("red"))
    except ValueError as e:
        return jsonify({"mensaje": str(e)}), 400
    return jsonify(resumen), 201


# ===================================================== CALIDAD DE INTERNET
@app.route("/quality", methods=["GET"])
def obtenerMediciones():
    limite = request.args.get("limite", 100, type=int)
    destino = request.args.get("destino")
    if destino:
        filas = database.consultar(
            "SELECT * FROM mediciones WHERE destino = %s ORDER BY fecha DESC LIMIT %s", (destino, limite)
        )
    else:
        filas = database.consultar("SELECT * FROM mediciones ORDER BY fecha DESC LIMIT %s", (limite,))
    return jsonify(filas)


@app.route("/quality/summary", methods=["GET"])
def resumenCalidad():
    """Promedio por ronda de medición (para la gráfica)."""
    horas = request.args.get("horas", 24, type=int)
    filas = database.consultar(
        """SELECT fecha, ROUND(AVG(latencia_ms), 1) AS latencia_ms, ROUND(AVG(jitter_ms), 1) AS jitter_ms,
                  ROUND(AVG(perdida_pct), 1) AS perdida_pct, MAX(dns_ms) AS dns_ms
           FROM mediciones
           WHERE fecha >= NOW() - INTERVAL %s HOUR
           GROUP BY fecha ORDER BY fecha""",
        (horas,),
    )
    return jsonify(filas)


# POST: medir el internet ahora mismo (tarda ~2 segundos)
@app.route("/quality/run", methods=["POST"])
def medirAhora():
    return jsonify(medidor.medir_y_guardar()), 201


@app.route("/outages", methods=["GET"])
def obtenerCortes():
    return jsonify(database.consultar("SELECT * FROM cortes ORDER BY inicio DESC"))


# ================================================================ ALERTAS
@app.route("/alerts", methods=["GET"])
def obtenerAlertas():
    limite = request.args.get("limite", 50, type=int)
    return jsonify(database.consultar("SELECT * FROM alertas ORDER BY id DESC LIMIT %s", (limite,)))


#Validar que la app es la principal, cambiar el puerto
if __name__ == "__main__":
    try:
        database.crear_tablas()
        asegurar_admin()
    except pymysql.err.OperationalError:
        print("[ERROR] No se pudo conectar a MySQL. Abre XAMPP y dale Start a MySQL.")
        sys.exit(1)
    if "--red" in sys.argv:
        # Modo red: otras compus del mismo Wi-Fi pueden entrar con http://<tu IP>:5000
        # Sin debug, porque el depurador de Flask no debe quedar abierto a la red.
        print("[RED] Modo red: entra desde otra compu con http://<IP de esta compu>:5000")
        app.run(host="0.0.0.0", port=5000, debug=False)
    else:
        app.run(debug=True, port=5000)
