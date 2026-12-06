"""
Alertas: se guardan en la base de datos y, si hay token, se mandan a Telegram.

Para configurar Telegram:
 1. En Telegram hablen con @BotFather -> /newbot -> les da un TOKEN.
 2. Mándenle cualquier mensaje a su bot.
 3. Abran https://api.telegram.org/bot<TOKEN>/getUpdates y copien "chat":{"id": ...}
 4. Pongan TELEGRAM_TOKEN y TELEGRAM_CHAT_ID en el archivo .env
"""
import json
import urllib.parse
import urllib.request

import database
from config import TELEGRAM_CHAT_ID, TELEGRAM_TOKEN

ICONOS = {
    "nuevo": "🆕",
    "caido": "⚠️",
    "regreso": "✅",
    "corte": "🔴",
    "restablecido": "🟢",
    "latencia": "🐢",
}


def enviar(tipo, mensaje):
    texto = f"{ICONOS.get(tipo, '📡')} {mensaje}"
    database.ejecutar(
        "INSERT INTO alertas (tipo, mensaje, fecha) VALUES (%s, %s, %s)",
        (tipo, mensaje, database.ahora()),
    )
    try:
        print("[ALERTA]", texto)
    except UnicodeEncodeError:
        print("[ALERTA]", mensaje)

    if TELEGRAM_TOKEN and TELEGRAM_CHAT_ID:
        _mandar_telegram(f"NetWatch\n{texto}")


def _mandar_telegram(texto):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    datos = urllib.parse.urlencode({"chat_id": TELEGRAM_CHAT_ID, "text": texto}).encode()
    try:
        with urllib.request.urlopen(url, data=datos, timeout=10) as r:
            respuesta = json.loads(r.read())
            if not respuesta.get("ok"):
                print("[TELEGRAM] Error:", respuesta)
    except Exception as e:  # sin internet, token malo, etc.
        print("[TELEGRAM] No se pudo enviar:", e)
