-- =============================================================
--  NetWatch - Base de datos MySQL
--  Se ejecuta sola al arrancar la API (database.crear_tablas()).
--  También se puede abrir y ejecutar en MySQL Workbench o phpMyAdmin.
-- =============================================================

CREATE DATABASE IF NOT EXISTS netwatch CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE netwatch;

-- Inventario: un renglón por cada dispositivo que se ha visto en la red
CREATE TABLE IF NOT EXISTS dispositivos (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    ip           VARCHAR(15)  NOT NULL UNIQUE,         -- 192.168.1.15
    mac          VARCHAR(17),                          -- AA:BB:CC:DD:EE:FF
    fabricante   VARCHAR(100),                         -- Raspberry Pi, TP-Link, ...
    hostname     VARCHAR(255),                         -- nombre que da la red (si lo da)
    nombre       VARCHAR(100),                         -- alias que le ponemos ("Laptop de Joshua")
    puertos      VARCHAR(255) DEFAULT '',              -- puertos abiertos: "22,80,443"
    conocido     TINYINT(1)   NOT NULL DEFAULT 0,      -- 1 = lo reconocemos, 0 = desconocido
    estado       VARCHAR(10)  NOT NULL DEFAULT 'activo', -- activo o caido
    latencia_ms  DOUBLE,                               -- último ping a ese dispositivo
    primera_vez  DATETIME     NOT NULL,                -- cuándo apareció por primera vez
    ultima_vez   DATETIME     NOT NULL                 -- última vez que respondió
);

-- Historial de cada dispositivo: cada escaneo guarda si estaba activo o caído
CREATE TABLE IF NOT EXISTS historial_dispositivos (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    ip           VARCHAR(15)  NOT NULL,
    estado       VARCHAR(10)  NOT NULL,
    latencia_ms  DOUBLE,
    fecha        DATETIME     NOT NULL,
    INDEX idx_hist_ip (ip, fecha)
);

-- Calidad de internet: una medición por destino en cada ronda
CREATE TABLE IF NOT EXISTS mediciones (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    destino      VARCHAR(100) NOT NULL,                -- 8.8.8.8, 1.1.1.1, google.com
    latencia_ms  DOUBLE,                               -- promedio (NULL si no respondió)
    jitter_ms    DOUBLE,                               -- variación entre pings
    perdida_pct  DOUBLE       NOT NULL,                -- porcentaje de paquetes perdidos
    dns_ms       DOUBLE,                               -- tiempo en resolver un dominio
    estado       VARCHAR(10)  NOT NULL,                -- NORMAL, ALTA o CAIDO
    fecha        DATETIME     NOT NULL,
    INDEX idx_med_fecha (fecha)
);

-- Cortes de internet: inicio, fin y cuánto duró
CREATE TABLE IF NOT EXISTS cortes (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    inicio       DATETIME     NOT NULL,
    fin          DATETIME,                             -- NULL mientras el corte sigue
    duracion_seg INT
);

-- Usuarios que pueden entrar al sistema (login / registro)
-- La contraseña NUNCA se guarda tal cual: se guarda un hash (texto revuelto)
CREATE TABLE IF NOT EXISTS usuarios (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    nombre        VARCHAR(100) NOT NULL,
    correo        VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    rol           VARCHAR(10)  NOT NULL DEFAULT 'usuario',    -- admin, tecnico o usuario
    estado        VARCHAR(10)  NOT NULL DEFAULT 'pendiente',  -- pendiente, aprobado o rechazado
    creado        DATETIME     NOT NULL,
    revisado      DATETIME,                                   -- cuándo lo aprobó o rechazó el admin
    ultimo_login  DATETIME
);

-- Si la tabla ya existía (versión anterior sin administrador), le agregamos las columnas nuevas
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS rol      VARCHAR(10) NOT NULL DEFAULT 'usuario'   AFTER password_hash;
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS estado   VARCHAR(10) NOT NULL DEFAULT 'pendiente' AFTER rol;
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS revisado DATETIME AFTER creado;

-- Alertas enviadas (también se mandan por Telegram si está configurado)
CREATE TABLE IF NOT EXISTS alertas (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    tipo         VARCHAR(20)  NOT NULL,                -- nuevo, caido, regreso, corte, restablecido, latencia
    mensaje      VARCHAR(500) NOT NULL,
    fecha        DATETIME     NOT NULL
);
