"""
Configuración de NetWatch.

Lee el archivo `.env` de la carpeta principal (si existe) sin instalar
librerías extra. Copien `.env.example` como `.env` y llenen sus datos.
"""
import os
import sys
from pathlib import Path

# La consola de Windows a veces no soporta emojis: así no truena al imprimir
for _flujo in (sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

CARPETA_PROYECTO = Path(__file__).resolve().parent.parent


def _cargar_env():
    archivo = CARPETA_PROYECTO / ".env"
    if not archivo.exists():
        return
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env()

# MySQL (XAMPP). Por defecto XAMPP usa usuario "root" sin contraseña.
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "netwatch"),
}

# Clave para firmar la sesión del login. Cámbienla en el .env por un texto largo y secreto.
SECRET_KEY = os.getenv("SECRET_KEY") or "netwatch-clave-de-desarrollo-cambiar"

# Telegram (si están vacíos, las alertas solo se imprimen y se guardan en la BD)
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Red a escanear. Vacío = se detecta sola (ej. 192.168.1.0/24)
RED = os.getenv("NETWATCH_RED", "")

# Umbral de latencia: arriba de esto el estado es "ALTA"
UMBRAL_LATENCIA_MS = float(os.getenv("NETWATCH_UMBRAL_MS", "100"))

# Cada cuánto corre el monitor automático (monitor.py)
MINUTOS_ESCANEO = int(os.getenv("NETWATCH_MIN_ESCANEO", "10"))
MINUTOS_MEDICION = int(os.getenv("NETWATCH_MIN_MEDICION", "2"))
