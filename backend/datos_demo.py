"""
Llena la base de datos con datos de EJEMPLO para ver la página funcionando
sin tener que escanear (útil para diseñar o presentar en clase).

Uso:
    python datos_demo.py          -> borra todo y mete datos de ejemplo
    python datos_demo.py --vaciar -> solo borra todo (base limpia)
"""
import random
import sys
from datetime import datetime, timedelta

import database

DISPOSITIVOS = [
    # ip, mac, fabricante, hostname, nombre, puertos, conocido, estado
    ("192.168.1.1", "50:C7:BF:12:34:56", "TP-Link", "router.local", "Router de la casa", "53,80,443", 1, "activo"),
    ("192.168.1.10", "00:E0:4C:68:0A:11", "Realtek", "LAPTOP-JOSHUA", "Laptop de Joshua", "135,139,445", 1, "activo"),
    ("192.168.1.12", "DA:4F:21:9C:77:01", "MAC privada (celular)", None, "Celular de Ricardo", "62078", 1, "activo"),
    ("192.168.1.15", "B8:27:EB:3D:91:2A", "Raspberry Pi", "raspberrypi", "Raspberry del proyecto", "22,80", 1, "caido"),
    ("192.168.1.20", "F4:F5:D8:10:20:30", "Google", "Chromecast-Sala", "Chromecast de la sala", "8008,8009", 1, "activo"),
    ("192.168.1.31", "24:0A:C4:AA:BB:CC", "Espressif (IoT)", None, "Foco inteligente", "80", 1, "activo"),
    ("192.168.1.44", "00:1B:63:84:45:E6", "Apple", "MacBook-de-Esteban", "MacBook de Esteban", "", 1, "activo"),
    ("192.168.1.57", "9E:2B:7C:11:00:FA", "MAC privada (celular)", None, None, "", 0, "activo"),
    ("192.168.1.80", "00:00:0C:5F:00:01", "Cisco", None, None, "22,23,80", 0, "activo"),
    ("192.168.1.100", "08:00:27:4B:1C:9D", "VirtualBox", "ubuntu-vm", "Máquina virtual", "22", 1, "caido"),
]


def vaciar():
    for tabla in ("dispositivos", "historial_dispositivos", "mediciones", "cortes", "alertas"):
        database.ejecutar(f"TRUNCATE TABLE {tabla}")  # borra todo y reinicia los id


def fecha(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def llenar():
    ahora = datetime.now().replace(microsecond=0)
    hace_3_dias = ahora - timedelta(days=3)

    for ip, mac, fab, host, nombre, puertos, conocido, estado in DISPOSITIVOS:
        lat = None if estado == "caido" else round(random.uniform(1, 25), 1)
        ultima = ahora - timedelta(hours=random.randint(2, 20)) if estado == "caido" else ahora
        database.ejecutar(
            """INSERT INTO dispositivos (ip, mac, fabricante, hostname, nombre, puertos, conocido, estado,
               latencia_ms, primera_vez, ultima_vez) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (ip, mac, fab, host, nombre, puertos, conocido, estado, lat, fecha(hace_3_dias), fecha(ultima)),
        )
        # historial: un escaneo cada hora durante 24 h
        for h in range(24, -1, -1):
            t = ahora - timedelta(hours=h)
            activo = estado == "activo" or t < ultima
            if ip == "192.168.1.12" and 2 <= h % 8 <= 3:  # el celular se desconecta a ratos
                activo = False
            database.ejecutar(
                "INSERT INTO historial_dispositivos (ip, estado, latencia_ms, fecha) VALUES (%s,%s,%s,%s)",
                (ip, "activo" if activo else "caido", round(random.uniform(1, 25), 1) if activo else None, fecha(t)),
            )

    # mediciones de calidad: cada 15 min durante 24 h, con un corte y una hora lenta
    corte_inicio = ahora - timedelta(hours=9, minutes=30)
    corte_fin = corte_inicio + timedelta(minutes=45)
    t = ahora - timedelta(hours=24)
    while t <= ahora:
        en_corte = corte_inicio <= t < corte_fin
        hora_lenta = 20 <= t.hour <= 21  # "hora pico" en la noche
        dns = round(random.uniform(8, 40), 1)
        for destino, base in (("8.8.8.8", 22), ("1.1.1.1", 18), ("google.com", 25)):
            if en_corte:
                lat, jit, perd, est, d = None, 0, 100.0, "CAIDO", None
            else:
                lat = round(base + random.uniform(-4, 8) + (110 if hora_lenta else 0), 1)
                jit = round(random.uniform(0.5, 4) + (15 if hora_lenta else 0), 1)
                perd = random.choice([0, 0, 0, 0, 0, 20]) if not hora_lenta else random.choice([0, 20, 40])
                est = "ALTA" if lat > 100 else "NORMAL"
                d = dns
            database.ejecutar(
                """INSERT INTO mediciones (destino, latencia_ms, jitter_ms, perdida_pct, dns_ms, estado, fecha)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (destino, lat, jit, perd, d, est, fecha(t)),
            )
        t += timedelta(minutes=15)

    dur = int((corte_fin - corte_inicio).total_seconds())
    database.ejecutar("INSERT INTO cortes (inicio, fin, duracion_seg) VALUES (%s,%s,%s)",
                      (fecha(corte_inicio), fecha(corte_fin), dur))

    for tipo, msg, dt in [
        ("corte", "Se cayó el internet (ningún destino responde)", corte_inicio),
        ("restablecido", "Regresó el internet. El corte duró 45 min 0 s", corte_fin),
        ("latencia", "Latencia alta: 131.4 ms (umbral 100 ms)", ahora.replace(hour=20, minute=15) - timedelta(days=1 if ahora.hour < 21 else 0)),
        ("nuevo", "Apareció un dispositivo nuevo: 192.168.1.80 (Cisco, MAC 00:00:0C:5F:00:01)", ahora - timedelta(hours=5)),
        ("caido", "El dispositivo Raspberry del proyecto (192.168.1.15) se cayó", ahora - timedelta(hours=3)),
        ("nuevo", "Apareció un dispositivo nuevo: 192.168.1.57 (MAC privada (celular), MAC 9E:2B:7C:11:00:FA)", ahora - timedelta(minutes=40)),
    ]:
        database.ejecutar("INSERT INTO alertas (tipo, mensaje, fecha) VALUES (%s,%s,%s)", (tipo, msg, fecha(dt)))


if __name__ == "__main__":
    database.crear_tablas()
    vaciar()
    if "--vaciar" in sys.argv:
        print("Base de datos vacía.")
    else:
        llenar()
        print(f"Datos de ejemplo cargados en la base MySQL '{database.DB_CONFIG['database']}'")
