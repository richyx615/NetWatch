"""
MÓDULO 2 - CALIDAD DEL INTERNET: "¿qué tan bien funciona?"

Por cada destino hace varios pings y calcula:
  - Latencia: promedio de lo que tardó en responder (ms)
  - Jitter: qué tanto varía la latencia entre un ping y otro (ms)
  - Pérdida: % de pings que no regresaron
Además mide cuánto tarda el DNS en resolver un dominio.

Lógica de estado:
  si el ping falla           -> CAIDO
  si latencia > umbral (100) -> ALTA
  si no                      -> NORMAL

Se puede probar solo:  python medidor.py
"""
import socket
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

import alertas
import database
from config import UMBRAL_LATENCIA_MS
from scanner import hacer_ping

DESTINOS = ["8.8.8.8", "1.1.1.1", "google.com"]
PINGS_POR_DESTINO = 5
DOMINIO_DNS = "www.wikipedia.org"


def calcular_estado(latencia, perdida):
    if latencia is None or perdida >= 100:
        return "CAIDO"
    if latencia > UMBRAL_LATENCIA_MS:
        return "ALTA"
    return "NORMAL"


def medir_destino(destino):
    resultados = []
    for _ in range(PINGS_POR_DESTINO):
        resultados.append(hacer_ping(destino, timeout_ms=1500))
        time.sleep(0.2)
    ok = [r for r in resultados if r is not None]

    perdida = round(100 * (PINGS_POR_DESTINO - len(ok)) / PINGS_POR_DESTINO, 1)
    latencia = round(statistics.mean(ok), 1) if ok else None
    # Jitter = promedio de la diferencia entre pings consecutivos
    jitter = round(statistics.mean(abs(a - b) for a, b in zip(ok, ok[1:])), 1) if len(ok) > 1 else 0.0
    return {
        "destino": destino,
        "latencia_ms": latencia,
        "jitter_ms": jitter,
        "perdida_pct": perdida,
        "estado": calcular_estado(latencia, perdida),
    }


def medir_dns(dominio=DOMINIO_DNS):
    inicio = time.perf_counter()
    try:
        socket.getaddrinfo(dominio, 80)
    except socket.gaierror:
        return None
    return round((time.perf_counter() - inicio) * 1000, 1)


def medir_y_guardar():
    fecha = database.ahora()
    with ThreadPoolExecutor(max_workers=len(DESTINOS)) as pool:
        resultados = list(pool.map(medir_destino, DESTINOS))
    dns = medir_dns()

    for r in resultados:
        r["dns_ms"] = dns
        r["fecha"] = fecha
        database.ejecutar(
            """INSERT INTO mediciones (destino, latencia_ms, jitter_ms, perdida_pct, dns_ms, estado, fecha)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (r["destino"], r["latencia_ms"], r["jitter_ms"], r["perdida_pct"], dns, r["estado"], fecha),
        )

    # ---- detección de cortes: si TODOS los destinos fallan, no hay internet
    sin_internet = all(r["estado"] == "CAIDO" for r in resultados)
    corte_abierto = database.consultar_uno("SELECT * FROM cortes WHERE fin IS NULL ORDER BY id DESC LIMIT 1")

    if sin_internet and corte_abierto is None:
        database.ejecutar("INSERT INTO cortes (inicio) VALUES (%s)", (fecha,))
        alertas.enviar("corte", "Se cayó el internet (ningún destino responde)")
    elif not sin_internet and corte_abierto is not None:
        from datetime import datetime
        duracion = int((datetime.fromisoformat(fecha) - datetime.fromisoformat(corte_abierto["inicio"])).total_seconds())
        database.ejecutar("UPDATE cortes SET fin = %s, duracion_seg = %s WHERE id = %s", (fecha, duracion, corte_abierto["id"]))
        alertas.enviar("restablecido", f"Regresó el internet. El corte duró {duracion // 60} min {duracion % 60} s")

    # ---- latencia alta en promedio
    latencias = [r["latencia_ms"] for r in resultados if r["latencia_ms"] is not None]
    promedio = round(statistics.mean(latencias), 1) if latencias else None
    if promedio is not None and promedio > UMBRAL_LATENCIA_MS:
        alertas.enviar("latencia", f"Latencia alta: {promedio} ms (umbral {UMBRAL_LATENCIA_MS:g} ms)")

    return {
        "fecha": fecha,
        "latencia_promedio_ms": promedio,
        "dns_ms": dns,
        "estado_general": "CAIDO" if sin_internet else calcular_estado(promedio, 0),
        "resultados": resultados,
    }


if __name__ == "__main__":
    database.crear_tablas()
    print("Midiendo calidad de internet...")
    r = medir_y_guardar()
    for m in r["resultados"]:
        print(f"  {m['destino']:<12} latencia {m['latencia_ms']} ms | jitter {m['jitter_ms']} ms | "
              f"pérdida {m['perdida_pct']}% | {m['estado']}")
    print(f"  DNS: {r['dns_ms']} ms  ->  Estado general: {r['estado_general']}")
