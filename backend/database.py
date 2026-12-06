"""
Conexión con la base de datos MySQL (XAMPP).

Antes de arrancar:  abrir el panel de XAMPP y darle "Start" a MySQL.
La base "netwatch" y sus tablas se crean solas (ver schema.sql).
Para verla: phpMyAdmin (http://localhost/phpmyadmin) o MySQL Workbench.
"""
from datetime import datetime
from decimal import Decimal

import pymysql

from config import CARPETA_PROYECTO, DB_CONFIG  # noqa: F401  (DB_CONFIG se usa también desde fuera)

SCHEMA = CARPETA_PROYECTO / "backend" / "schema.sql"


def ahora():
    """Fecha y hora actual en el formato de MySQL: 2026-11-20 10:45:00"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def conectar(con_base=True):
    return pymysql.connect(
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        database=DB_CONFIG["database"] if con_base else None,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,  # regresa diccionarios {"ip": ...}
        autocommit=True,
    )


def crear_tablas():
    """Ejecuta schema.sql: crea la base 'netwatch' y las tablas si no existen."""
    sql = SCHEMA.read_text(encoding="utf-8")
    sql = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))
    sql = sql.replace("netwatch", DB_CONFIG["database"])
    con = conectar(con_base=False)
    with con.cursor() as cur:
        for sentencia in sql.split(";"):
            if sentencia.strip():
                cur.execute(sentencia)
    con.close()


def _limpiar(fila):
    """Convierte fechas y decimales de MySQL a tipos que entiende JSON."""
    for clave, valor in fila.items():
        if isinstance(valor, datetime):
            fila[clave] = valor.isoformat()
        elif isinstance(valor, Decimal):
            fila[clave] = int(valor) if valor == valor.to_integral_value() else float(valor)
    return fila


def consultar(sql, parametros=()):
    """SELECT que regresa una lista de diccionarios."""
    con = conectar()
    with con.cursor() as cur:
        cur.execute(sql, parametros)
        filas = [_limpiar(f) for f in cur.fetchall()]
    con.close()
    return filas


def consultar_uno(sql, parametros=()):
    """SELECT que regresa un solo diccionario (o None)."""
    filas = consultar(sql, parametros)
    return filas[0] if filas else None


def ejecutar(sql, parametros=()):
    """INSERT / UPDATE / DELETE. Regresa el id insertado."""
    con = conectar()
    with con.cursor() as cur:
        cur.execute(sql, parametros)
        nuevo_id = cur.lastrowid
    con.close()
    return nuevo_id
