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
    return None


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
    return {"id": usuario["id"], "nombre": usuario["nombre"], "correo": usuario["correo"]}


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

    #Guardamos el hash de la contraseña, no la contraseña
    nuevo_id = database.ejecutar(
        "INSERT INTO usuarios (nombre, correo, password_hash, creado, ultimo_login) VALUES (%s, %s, %s, %s, %s)",
        (nombre, correo, generate_password_hash(password), database.ahora(), database.ahora()),
    )

    #Al registrarse queda con la sesión iniciada
    session.clear()
    session["usuario_id"] = nuevo_id
    session["nombre"] = nombre
    return jsonify({
        "mensaje": "Cuenta creada correctamente",
        "usuario": {"id": nuevo_id, "nombre": nombre, "correo": correo},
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
    if not usuario:  # el usuario se borró de la base
        session.clear()
        return jsonify({"mensaje": "No has iniciado sesión"}), 401
    return jsonify(datos_usuario(usuario))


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
    except pymysql.err.OperationalError:
        print("❌ No se pudo conectar a MySQL. Abre XAMPP y dale Start a MySQL.")
        sys.exit(1)
    app.run(debug=True, port=5000)
