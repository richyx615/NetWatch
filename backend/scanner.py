"""
MÓDULO 1 - INVENTARIO: "¿quién está conectado?"

Pasos:
 1. Detecta la red local (ej. 192.168.1.0/24).
 2. Hace ping a todas las IPs al mismo tiempo (hilos) para ver cuáles responden.
 3. Lee la tabla ARP del sistema para sacar la MAC de cada IP.
 4. Revisa algunos puertos comunes en cada dispositivo activo.
 5. Guarda todo en la base de datos y lanza alertas.

AVISO: Solo usar en nuestra propia red o con permiso del administrador.
Se puede probar solo:  python scanner.py
"""
import ipaddress
import platform
import re
import socket
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import alertas
import database
from config import RED

ES_WINDOWS = platform.system() == "Windows"
SIN_VENTANA = {"creationflags": subprocess.CREATE_NO_WINDOW} if ES_WINDOWS else {}

# Puertos que revisamos y para qué sirven normalmente
PUERTOS_COMUNES = {
    21: "FTP", 22: "SSH", 23: "Telnet", 53: "DNS", 80: "HTTP",
    139: "NetBIOS", 443: "HTTPS", 445: "SMB", 554: "RTSP (cámaras)",
    3389: "Escritorio remoto", 8008: "Chromecast", 8080: "HTTP alterno",
    9100: "Impresora", 62078: "iPhone",
}

# Primeros 3 bytes de la MAC (OUI) -> fabricante. Lista corta de ejemplo.
# Mejora opcional: pip install mac-vendor-lookup (lista completa).
FABRICANTES = {
    "B8:27:EB": "Raspberry Pi", "DC:A6:32": "Raspberry Pi", "E4:5F:01": "Raspberry Pi",
    "00:50:56": "VMware", "00:0C:29": "VMware", "08:00:27": "VirtualBox",
    "00:15:5D": "Microsoft Hyper-V", "24:0A:C4": "Espressif (IoT)",
    "30:AE:A4": "Espressif (IoT)", "00:E0:4C": "Realtek", "00:00:0C": "Cisco",
    "00:E0:FC": "Huawei", "50:C7:BF": "TP-Link", "00:17:88": "Philips Hue",
}

LIMITE_HOSTS = 1024  # para no escanear redes gigantes por error


# ---------------------------------------------------------------- utilidades
def hacer_ping(ip, timeout_ms=1000):
    """Regresa la latencia en ms, o None si no respondió."""
    if ES_WINDOWS:
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), ip]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, timeout_ms // 1000)), ip]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout_ms / 1000 + 2, **SIN_VENTANA)
    except (subprocess.TimeoutExpired, OSError):
        return None
    salida = r.stdout.decode("latin-1", errors="ignore")
    if "ttl=" not in salida.lower():  # "TTL=" solo aparece si de verdad respondió
        return None
    m = re.search(r"(?:time|tiempo)\s*[=<]\s*([\d.,]+)", salida, re.IGNORECASE)
    return float(m.group(1).replace(",", ".")) if m else 0.0


def red_local():
    """Detecta la IP de esta computadora y regresa su red /24."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # no manda nada, solo elige la interfaz
        mi_ip = s.getsockname()[0]
    except OSError:
        mi_ip = "192.168.1.100"
    finally:
        s.close()
    return str(ipaddress.ip_network(f"{mi_ip}/24", strict=False)), mi_ip


def leer_tabla_arp():
    """Lee 'arp -a' y regresa {ip: mac}."""
    try:
        r = subprocess.run(["arp", "-a"], capture_output=True, timeout=10, **SIN_VENTANA)
    except (subprocess.TimeoutExpired, OSError):
        return {}
    texto = r.stdout.decode("latin-1", errors="ignore")
    tabla = {}
    for ip, mac in re.findall(r"(\d+\.\d+\.\d+\.\d+)\D+?((?:[0-9a-fA-F]{1,2}[:-]){5}[0-9a-fA-F]{1,2})", texto):
        mac = ":".join(p.zfill(2) for p in re.split("[:-]", mac)).upper()
        if mac != "FF:FF:FF:FF:FF:FF" and not mac.startswith("01:00:5E"):
            tabla[ip] = mac
    return tabla


def mi_mac():
    n = uuid.getnode()
    return ":".join(f"{(n >> i) & 0xFF:02X}" for i in range(40, -1, -8))


def buscar_fabricante(mac):
    if not mac:
        return "Desconocido"
    # Si el 2º bit del primer byte está prendido, la MAC es "privada/aleatoria"
    # (los celulares modernos la usan para no ser rastreados)
    if int(mac[:2], 16) & 0b10:
        return "MAC privada (celular)"
    try:
        from mac_vendor_lookup import MacLookup  # opcional
        return MacLookup().lookup(mac)
    except Exception:
        return FABRICANTES.get(mac[:8], "Desconocido")


def buscar_hostname(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except (socket.herror, socket.gaierror, OSError):
        return None


def puerto_abierto(ip, puerto, timeout=0.4):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((ip, puerto)) == 0


def revisar_puertos(ip):
    return [p for p in PUERTOS_COMUNES if puerto_abierto(ip, p)]


# ------------------------------------------------------------------ escaneo
def validar_red(red):
    """Solo permitimos redes privadas y no demasiado grandes."""
    net = ipaddress.ip_network(red, strict=False)
    if not net.is_private:
        raise ValueError("Solo se pueden escanear redes privadas (192.168.x.x, 10.x.x.x, 172.16-31.x.x)")
    if net.num_addresses > LIMITE_HOSTS:
        raise ValueError(f"La red es muy grande (máximo {LIMITE_HOSTS} direcciones, usa /22 o más chica)")
    return net


def escanear(red=None):
    """Escanea la red y regresa una lista de dispositivos encontrados (sin guardar)."""
    red = red or RED or red_local()[0]
    net = validar_red(red)
    _, ip_propia = red_local()
    ips = [str(h) for h in net.hosts()]

    # 1) ping a todas las IPs en paralelo
    with ThreadPoolExecutor(max_workers=64) as pool:
        latencias = dict(zip(ips, pool.map(hacer_ping, ips)))
    activos = {ip: lat for ip, lat in latencias.items() if lat is not None}

    # 2) MACs desde la tabla ARP (se llena gracias a los pings)
    arp = leer_tabla_arp()
    # A veces hay equipos que no responden ping pero sí están en ARP
    for ip in arp:
        if ip in ips and ip not in activos:
            activos[ip] = None

    # 3) hostname y puertos de cada activo
    def detalle(ip):
        mac = mi_mac() if ip == ip_propia else arp.get(ip)
        return {
            "ip": ip,
            "mac": mac,
            "fabricante": "Esta computadora" if ip == ip_propia else buscar_fabricante(mac),
            "hostname": buscar_hostname(ip),
            "puertos": revisar_puertos(ip),
            "latencia_ms": activos[ip],
        }

    with ThreadPoolExecutor(max_workers=32) as pool:
        dispositivos = list(pool.map(detalle, sorted(activos, key=ipaddress.ip_address)))
    return str(net), dispositivos


def escanear_y_guardar(red=None):
    """Escanea, guarda en la BD, compara con lo anterior y lanza alertas."""
    inicio = time.time()
    red, encontrados = escanear(red)
    fecha = database.ahora()
    net = ipaddress.ip_network(red)
    nuevos, regresaron, caidos = [], [], []

    for d in encontrados:
        previo = database.consultar_uno("SELECT * FROM dispositivos WHERE ip = %s", (d["ip"],))
        puertos = ",".join(str(p) for p in d["puertos"])
        if previo is None:
            database.ejecutar(
                """INSERT INTO dispositivos (ip, mac, fabricante, hostname, puertos, conocido,
                   estado, latencia_ms, primera_vez, ultima_vez)
                   VALUES (%s, %s, %s, %s, %s, 0, 'activo', %s, %s, %s)""",
                (d["ip"], d["mac"], d["fabricante"], d["hostname"], puertos, d["latencia_ms"], fecha, fecha),
            )
            nuevos.append(d["ip"])
            alertas.enviar("nuevo", f"Apareció un dispositivo nuevo: {d['ip']} ({d['fabricante']}, MAC {d['mac'] or '?'})")
        else:
            database.ejecutar(
                """UPDATE dispositivos SET mac = COALESCE(%s, mac), fabricante = %s,
                   hostname = COALESCE(%s, hostname), puertos = %s, estado = 'activo',
                   latencia_ms = %s, ultima_vez = %s WHERE ip = %s""",
                (d["mac"], d["fabricante"], d["hostname"], puertos, d["latencia_ms"], fecha, d["ip"]),
            )
            if previo["estado"] == "caido":
                regresaron.append(d["ip"])
                if previo["conocido"]:
                    alertas.enviar("regreso", f"{previo['nombre'] or d['ip']} volvió a conectarse")
        database.ejecutar(
            "INSERT INTO historial_dispositivos (ip, estado, latencia_ms, fecha) VALUES (%s, 'activo', %s, %s)",
            (d["ip"], d["latencia_ms"], fecha),
        )

    # Los que estaban activos en esta red y ya no respondieron -> caídos
    ips_encontradas = {d["ip"] for d in encontrados}
    for previo in database.consultar("SELECT * FROM dispositivos WHERE estado = 'activo'"):
        ip = previo["ip"]
        if ip in ips_encontradas or ipaddress.ip_address(ip) not in net:
            continue
        database.ejecutar("UPDATE dispositivos SET estado = 'caido' WHERE ip = %s", (ip,))
        database.ejecutar(
            "INSERT INTO historial_dispositivos (ip, estado, latencia_ms, fecha) VALUES (%s, 'caido', NULL, %s)",
            (ip, fecha),
        )
        caidos.append(ip)
        if previo["conocido"]:
            alertas.enviar("caido", f"El dispositivo {previo['nombre'] or ip} ({ip}) se cayó")

    return {
        "red": red,
        "fecha": fecha,
        "duracion_seg": round(time.time() - inicio, 1),
        "encontrados": len(encontrados),
        "nuevos": nuevos,
        "regresaron": regresaron,
        "caidos": caidos,
        "dispositivos": encontrados,
    }


if __name__ == "__main__":
    database.crear_tablas()
    print("Escaneando... (puede tardar unos segundos)")
    resumen = escanear_y_guardar()
    print(f"Red {resumen['red']}: {resumen['encontrados']} dispositivos en {resumen['duracion_seg']} s")
    for d in resumen["dispositivos"]:
        print(f"  {d['ip']:<16} {d['mac'] or '?':<18} {d['fabricante']:<22} puertos: {d['puertos']}")
