"""
Monitor automático (Avance 4).

Se deja corriendo en otra terminal y cada cierto tiempo:
  - mide la calidad del internet  (cada NETWATCH_MIN_MEDICION minutos, default 2)
  - escanea la red                (cada NETWATCH_MIN_ESCANEO minutos, default 10)
Las alertas se mandan solas por Telegram si está configurado el .env

Uso:  python monitor.py        (Ctrl + C para detenerlo)
"""
import time

import database
import medidor
import scanner
from config import MINUTOS_ESCANEO, MINUTOS_MEDICION


def main():
    database.crear_tablas()
    print(f"NetWatch monitor: medición cada {MINUTOS_MEDICION} min, escaneo cada {MINUTOS_ESCANEO} min")
    proximo_escaneo = 0
    proxima_medicion = 0
    while True:
        ahora = time.time()
        if ahora >= proxima_medicion:
            r = medidor.medir_y_guardar()
            print(f"[{r['fecha']}] Internet: {r['estado_general']} - {r['latencia_promedio_ms']} ms")
            proxima_medicion = ahora + MINUTOS_MEDICION * 60
        if ahora >= proximo_escaneo:
            r = scanner.escanear_y_guardar()
            print(f"[{r['fecha']}] Red {r['red']}: {r['encontrados']} dispositivos, "
                  f"{len(r['nuevos'])} nuevos, {len(r['caidos'])} caídos")
            proximo_escaneo = ahora + MINUTOS_ESCANEO * 60
        time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nMonitor detenido.")
