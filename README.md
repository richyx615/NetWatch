<p align="center"><img src="frontend/img/logo.svg" width="96" alt="Logo de NetWatch"></p>

# NetWatch

Monitor de red: **inventario de dispositivos** y **calidad de internet**, con API REST (**Flask**), base de datos **MySQL (XAMPP)**, página web y alertas por Telegram.

> **Aviso:** Solo escaneen su propia red o una donde tengan permiso del administrador.

---

## Qué hay en cada carpeta

```
NetWatch/
├── backend/
│   ├── app.py           ← API REST (Flask). También sirve la página web
│   ├── scanner.py       ← Módulo 1: escanea la red (IP, MAC, fabricante, puertos)
│   ├── medidor.py       ← Módulo 2: latencia, jitter, pérdida, DNS y cortes
│   ├── alertas.py       ← Guarda alertas y las manda a Telegram
│   ├── monitor.py       ← Corre escaneo + medición automáticamente cada X minutos
│   ├── database.py      ← Conexión con MySQL (pymysql)
│   ├── schema.sql       ← Crea la base "netwatch" y sus tablas
│   ├── config.py        ← Lee la configuración del archivo .env
│   └── datos_demo.py    ← Mete datos de ejemplo para presentar
├── frontend/
│   ├── index.html       ← La página (dashboard)
│   ├── styles.css       ← Diseño
│   ├── app.js           ← Pide los datos a la API y los dibuja
│   ├── login.html       ← Login y registro (con auth.js)
│   └── img/             ← Logo, íconos e imágenes de los dispositivos (SVG, funcionan sin internet)
├── insomnia/
│   └── NetWatch_Insomnia.json  ← Colección para importar en Insomnia
├── .env.example         ← Plantilla de configuración (MySQL y Telegram)
└── requirements.txt
```

## Cómo correrlo (Windows)

1. Abrir el **panel de XAMPP** y darle **Start** a **MySQL**.
   (Si su MySQL tiene contraseña, copien `.env.example` como `.env` y pónganla en `DB_PASSWORD`.)
2. Instalar dependencias (una sola vez), en la carpeta `NetWatch`:
   ```powershell
   pip install -r requirements.txt
   ```
3. (Opcional) cargar datos de ejemplo para ver la página llena:
   ```powershell
   cd backend
   python datos_demo.py
   ```
4. Arrancar la API (dentro de `backend`):
   ```powershell
   python app.py
   ```
5. Abrir en el navegador: **http://127.0.0.1:5000** → te manda al **login**. La primera vez dale a **Crear cuenta**.

La base de datos `netwatch` y sus tablas **se crean solas** la primera vez.

En la página, **Escanear red** escanea su red de verdad y **Medir internet** hace una medición.
Para borrar los datos de ejemplo: `python datos_demo.py --vaciar`.

### Entrar desde otra compu (misma red Wi-Fi)
```powershell
python app.py --red
```
En la otra compu abrir `http://<IP de la compu del servidor>:5000` (la IP sale con `ipconfig` → "Dirección IPv4").
Si Windows pregunta por el firewall, dar **Permitir**. Si usan VPN (NordVPN), apáguenla o permitan la red local.
Úsenlo solo en una red de confianza: en ese modo cualquiera del mismo Wi-Fi ve la página de login.

### Probar los módulos solos (Avance 2)
```powershell
cd backend
python scanner.py
python medidor.py
```

### Monitor automático + Telegram (Avance 4)
1. Copiar `.env.example` como `.env`.
2. En Telegram, hablar con **@BotFather** → `/newbot` → copiar el token en `TELEGRAM_TOKEN`.
3. Mandarle un mensaje al bot, abrir `https://api.telegram.org/bot<TOKEN>/getUpdates` y copiar el `chat.id` en `TELEGRAM_CHAT_ID`.
4. En otra terminal: `python monitor.py` (se queda corriendo).

## Endpoints de la API

### Login

Todas las rutas (menos las de `/auth`) piden haber **iniciado sesión**. Si no, responden `401`.

| Método | Ruta | Body (JSON) | Qué hace |
|---|---|---|---|
| POST | `/auth/register` | `{"nombre", "correo", "password"}` | Crea la cuenta (contraseña mínima de 8) y deja la sesión iniciada |
| POST | `/auth/login` | `{"correo", "password"}` | Inicia sesión |
| GET | `/auth/me` | – | Dice quién tiene la sesión |
| POST | `/auth/logout` | – | Cierra la sesión |

### Rangos (jerarquía)

| Nivel | Rango | Qué puede hacer |
|---|---|---|
| 1 | **Administrador** | Todo: aprobar, rechazar y borrar cuentas, cambiar rangos y dar admin, además de lo del Técnico |
| 2 | **Técnico** | Escanear la red, medir el internet, renombrar, marcar y borrar dispositivos |
| 3 | **Usuario** | Solo ver (dispositivos, calidad y alertas). En la página no le salen los botones de escanear, medir ni editar |

Al aprobar una cuenta entra como **Usuario**; el admin le cambia el rango con el selector de la tabla.
La API revisa el rango en cada petición: si un Usuario intenta escanear (aunque sea desde Insomnia) responde `403`.

### Administrador y solicitudes de registro

- El **primer usuario** que se registra se vuelve **administrador** y entra directo.
  (Si la base ya tenía usuarios de antes, el más antiguo se vuelve admin al arrancar `app.py`.)
- Todos los demás, al registrarse, quedan **pendientes**: no pueden iniciar sesión (responde `403`) hasta que el admin los apruebe.
- El admin ve la pestaña **Solicitudes** en la página, con dos tablas: solicitudes pendientes y todos los usuarios. Ahí puede **Aprobar**, **Rechazar** o **Quitar acceso**.
- Si el admin le quita el acceso a alguien que ya estaba dentro, su sesión se cierra en la siguiente petición.
- Las rutas `/admin/...` las revisa la API: si no eres admin responde `403`, aunque llames desde Insomnia.

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/admin/usuarios` | Todos los usuarios (`?estado=pendiente` para solo las solicitudes) |
| PUT | `/admin/usuarios/{id}/aprobar` | Aceptar la solicitud (o devolver el acceso) |
| PUT | `/admin/usuarios/{id}/rechazar` | Denegar la solicitud (o quitar el acceso) |
| PUT | `/admin/usuarios/{id}/rol` | Cambiar rango: body `{"rol": "tecnico"}` o `{"rol": "usuario"}` |
| PUT | `/admin/usuarios/{id}/admin` | Darle admin (solo si ya está aprobado; la página pide confirmar) |
| DELETE | `/admin/usuarios/{id}` | Borrar la cuenta |

- Las contraseñas se guardan como **hash** (con `werkzeug.security`), nunca en texto plano.
- La sesión se guarda en una **cookie** firmada con `SECRET_KEY` (pongan una propia en el `.env`).
- **En Insomnia:** primero corran *Registrar usuario* o *Iniciar sesión* (carpeta "0. Login"). Insomnia guarda la cookie solo y ya funcionan las demás peticiones.

### Rutas del sistema

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/stats` | Números del dashboard (activos, caídos, calidad actual) |
| GET | `/devices` | Lista de dispositivos (`?estado=activo`, `?conocido=false`, `?q=texto`) |
| GET | `/devices/{ip}` | Un dispositivo |
| PUT | `/devices/{ip}` | Ponerle nombre / marcarlo como conocido |
| DELETE | `/devices/{ip}` | Quitarlo del inventario |
| GET | `/devices/{ip}/history` | Historial activo/caído |
| POST | `/scan` | Escanear la red ahora |
| GET | `/quality` | Mediciones guardadas |
| GET | `/quality/summary` | Promedios por ronda (gráfica) |
| POST | `/quality/run` | Medir el internet ahora |
| GET | `/outages` | Cortes de internet |
| GET | `/alerts` | Alertas |

**Insomnia:** `Import` → seleccionar `insomnia/NetWatch_Insomnia.json`. La variable `base_url` ya apunta a `http://127.0.0.1:5000`.
Para `POST` y `PUT` se usa **Body → JSON**, igual que en clase. Ejemplo de `PUT /devices/192.168.1.57`:
```json
{ "nombre": "Celular de Ana", "conocido": true }
```

## Base de datos (MySQL)

Se llama **`netwatch`** y se crea sola al correr `app.py` (o `datos_demo.py`). Tablas (ver `backend/schema.sql`):

- **dispositivos** – inventario (ip, mac, fabricante, puertos, conocido, estado…)
- **historial_dispositivos** – cada escaneo: activo o caído
- **mediciones** – latencia, jitter, pérdida y DNS por destino
- **cortes** – inicio, fin y duración de cada caída del internet
- **alertas** – todo lo que se avisó
- **usuarios** – cuentas del login (nombre, correo, hash de la contraseña, rol admin/usuario y estado pendiente/aprobado/rechazado)

Para verla: **phpMyAdmin** (http://localhost/phpmyadmin, hay que prender también Apache en XAMPP) o **MySQL Workbench** (conexión `localhost:3306`, usuario `root`).
También pueden abrir `schema.sql` en Workbench y ejecutarlo a mano para mostrar cómo se crean las tablas.

## Lógica de estado

- Si el ping falla → **CAÍDO**
- Si la latencia es mayor a 100 ms → **ALTA**
- Si no → **NORMAL**
- Si **todos** los destinos (8.8.8.8, 1.1.1.1, google.com) fallan → se registra un **corte**.

## Notas

- Los celulares modernos usan **MAC privada (aleatoria)**; NetWatch lo detecta y lo marca así.
- El fabricante viene de una lista corta; para la lista completa: `pip install mac-vendor-lookup`.
- Las alertas de "se cayó" solo llegan de dispositivos marcados como **conocidos** (para no recibir spam de celulares que se duermen).
- Por seguridad, solo se permiten redes privadas y de máximo 1024 direcciones.
