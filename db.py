import os
import sqlite3

DB_PATH = os.environ.get("TAXICUENTAS_DB", "taxicuentas.db")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS Duenos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    telefono TEXT,
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    fecha_creacion TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS Usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dueno_id INTEGER,
    nombre_usuario TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    contrasena_hash TEXT NOT NULL,
    rol TEXT NOT NULL CHECK (rol IN ('SUPER_ADMIN', 'DUENO', 'COBRADOR')),
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    FOREIGN KEY (dueno_id) REFERENCES Duenos(id)
);

CREATE TABLE IF NOT EXISTS Taxistas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dueno_id INTEGER NOT NULL,
    nombre TEXT NOT NULL,
    placa TEXT NOT NULL,
    telefono_whatsapp TEXT,
    fecha_ingreso TEXT NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    cedula TEXT UNIQUE NOT NULL,
    numero_licencia TEXT UNIQUE NOT NULL,
    tipo_licencia TEXT NOT NULL,
    vencimiento_licencia TEXT NOT NULL,
    marca_modelo TEXT NOT NULL,
    anio INTEGER NOT NULL,
    cupo TEXT UNIQUE NOT NULL,
    direccion TEXT,
    FOREIGN KEY (dueno_id) REFERENCES Duenos(id)
);

CREATE TABLE IF NOT EXISTS Pagos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    taxista_id INTEGER NOT NULL,
    registrado_por INTEGER NOT NULL,
    fecha_cuota TEXT NOT NULL,
    monto REAL NOT NULL CHECK (monto > 0),
    fecha_hora_registro TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M', 'now')),
    FOREIGN KEY (taxista_id) REFERENCES Taxistas(id),
    FOREIGN KEY (registrado_por) REFERENCES Usuarios(id)
);

CREATE TABLE IF NOT EXISTS SolicitudesDomingo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    taxista_id INTEGER NOT NULL,
    fecha_domingo TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'PENDIENTE'
        CHECK (estado IN ('PENDIENTE', 'APROBADA', 'RECHAZADA')),
    fecha_solicitud TEXT NOT NULL DEFAULT (date('now')),
    resuelta_por INTEGER,
    fecha_resolucion TEXT,
    paz_y_salvo_verificado INTEGER NOT NULL DEFAULT 0
        CHECK (paz_y_salvo_verificado IN (0, 1)),
    motivo_rechazo TEXT,
    UNIQUE (taxista_id, fecha_domingo),
    FOREIGN KEY (taxista_id) REFERENCES Taxistas(id),
    FOREIGN KEY (resuelta_por) REFERENCES Usuarios(id)
);

CREATE TABLE IF NOT EXISTS Configuracion (
    dueno_id INTEGER PRIMARY KEY,
    hora_tope TEXT NOT NULL DEFAULT '18:00',
    zona_horaria TEXT NOT NULL DEFAULT 'America/Panama',
    FOREIGN KEY (dueno_id) REFERENCES Duenos(id)
);

CREATE TABLE IF NOT EXISTS HistorialCuotas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dueno_id INTEGER NOT NULL,
    monto REAL NOT NULL CHECK (monto >= 0),
    vigente_desde TEXT NOT NULL,
    modificado_por INTEGER NOT NULL,
    FOREIGN KEY (dueno_id) REFERENCES Duenos(id),
    FOREIGN KEY (modificado_por) REFERENCES Usuarios(id)
);

CREATE TABLE IF NOT EXISTS SolicitudesAbono (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    taxista_id INTEGER NOT NULL,
    cobrador_id INTEGER NOT NULL,
    monto REAL NOT NULL CHECK (monto > 0),
    fecha_solicitud TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'PENDIENTE'
        CHECK (estado IN ('PENDIENTE', 'APROBADA', 'RECHAZADA')),
    aprobado_por INTEGER,
    fecha_aprobacion TEXT,
    FOREIGN KEY (taxista_id) REFERENCES Taxistas(id),
    FOREIGN KEY (cobrador_id) REFERENCES Usuarios(id),
    FOREIGN KEY (aprobado_por) REFERENCES Usuarios(id)
);

CREATE TABLE IF NOT EXISTS Exoneraciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    taxista_id INTEGER NOT NULL,
    fecha TEXT NOT NULL,
    motivo TEXT NOT NULL,
    aprobado_por INTEGER,
    fecha_aprobacion TEXT,
    FOREIGN KEY (taxista_id) REFERENCES Taxistas(id),
    FOREIGN KEY (aprobado_por) REFERENCES Usuarios(id),
    UNIQUE(taxista_id, fecha)
);

CREATE TABLE IF NOT EXISTS Sesiones (
    token_hash TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL,
    fecha_creacion TEXT NOT NULL DEFAULT (datetime('now')),
    fecha_expiracion TEXT NOT NULL,
    FOREIGN KEY (usuario_id) REFERENCES Usuarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS Invitaciones (
    token_hash TEXT PRIMARY KEY,
    dueno_id INTEGER NOT NULL,
    tipo TEXT NOT NULL DEFAULT 'REGISTRO'
        CHECK (tipo IN ('REGISTRO', 'RECUPERACION')),
    usado INTEGER NOT NULL DEFAULT 0 CHECK (usado IN (0, 1)),
    fecha_creacion TEXT NOT NULL DEFAULT (datetime('now')),
    fecha_expiracion TEXT NOT NULL,
    FOREIGN KEY (dueno_id) REFERENCES Duenos(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ConfiguracionGlobal (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS EstadoSistema (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    ultima_actualizacion TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_unico_superadmin
ON Usuarios(rol) WHERE rol = 'SUPER_ADMIN';
"""


def get_connection(db_path=DB_PATH):
    """Abre una conexión con las llaves foráneas activadas (es por conexión en SQLite)."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn


def inicializar_db(db_path=DB_PATH):
    conn = get_connection(db_path)
    try:
        conn.executescript(ESQUEMA)
        conn.execute(
            """
            INSERT INTO EstadoSistema (id, ultima_actualizacion)
            VALUES (1, datetime('now'))
            ON CONFLICT(id) DO NOTHING
            """
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    inicializar_db()
    print("Base de datos inicializada correctamente.")
