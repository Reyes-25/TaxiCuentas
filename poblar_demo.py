from datetime import date, timedelta

from db import get_connection, inicializar_db
from seguridad import hashear_contrasena

# Hijas primero, para respetar las llaves foráneas.
TABLAS_A_LIMPIAR = [
    "Sesiones",
    "Invitaciones",
    "SolicitudesAbono",
    "Exoneraciones",
    "SolicitudesDomingo",
    "Pagos",
    "HistorialCuotas",
    "Configuracion",
    "Taxistas",
    "Usuarios",
    "Duenos",
    "ConfiguracionGlobal",
]


TIPOS_LICENCIA = [
    "C, E1",
    "C, D, E1",
    "C, D, E1, E2",
    "C, D, E1, E2, E3",
    "C, D, E1, F",
]

# (nombre, cedula, tipo_licencia, vencimiento, placa, cupo, marca_modelo, anio, telefono, direccion)
ROGELIO = (
    "Rogelio López", "8-768-34", "C, D, E1", "2030-12-31", "T54829", "8T-19402",
    "Toyota Yaris", 2018, "+507 6123-4567", None,
)

NOMBRES_FLOTA_1 = [
    "María Rodríguez", "Carlos Batista", "Ana Villarreal", "José Castillo",
    "Luis Pinzón", "Daniel Ortega", "Karen Samaniego", "Ricardo Mendoza",
    "Gabriel Cedeño",
]
DIRECCIONES_FLOTA_1 = [
    "Calle 5, Betania", "Vía Argentina, San Francisco", "Calle 8, Juan Díaz",
    "Avenida B, Santa Ana", "Barrio Balboa, La Chorrera", "Calle 12, San Miguelito",
]

NOMBRES_FLOTA_2 = [
    "Eduardo Quintero", "Marta Gómez", "Pablo Arosemena", "Rosa Jaén",
    "Víctor Herrera", "Lucía Barría", "Andrés Moreno", "Carmen Díaz",
    "Fernando Ruiz", "Sofía Aguilar",
]
DIRECCIONES_FLOTA_2 = [
    "Calle 11, Colón Centro", "Cristóbal", "Sabanitas", "Cativá",
    "Puerto Escondido", "Margarita",
]
MARCAS = [
    "Hyundai Accent", "Kia Rio", "Nissan Versa", "Toyota Corolla",
    "Chevrolet Spark", "Suzuki Swift",
]


def _generar_taxistas(nombres, direcciones, prefijo_cedula, prefijo_placa, prefijo_cupo, base):
    taxistas = []
    for i, nombre in enumerate(nombres, start=1):
        taxistas.append((
            nombre,
            f"{prefijo_cedula}-{base + i * 13}-{1000 + i * 37}",
            TIPOS_LICENCIA[i % len(TIPOS_LICENCIA)],
            f"{2027 + i % 5}-{(i % 12) + 1:02d}-28",
            f"{prefijo_placa}{base * 70 + i * 113}",
            f"{prefijo_cupo}-{base * 28 + i * 7}",
            MARCAS[i % len(MARCAS)],
            2015 + i % 9,
            f"+507 6{i % 10}{(i * 3) % 10}{i % 10}-{1000 + i * 111}",
            direcciones[(i - 1) % len(direcciones)],
        ))
    return taxistas


def _insertar_usuario(conn, usuario_id, dueno_id, nombre_usuario, contrasena, rol, nombre=None):
    conn.execute(
        "INSERT INTO Usuarios (id, dueno_id, nombre_usuario, nombre, contrasena_hash, rol) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (usuario_id, dueno_id, nombre_usuario, nombre, hashear_contrasena(contrasena), rol),
    )


def _insertar_taxista(conn, dueno_id, taxista, fecha_ingreso):
    (nombre, cedula, tipo, vencimiento, placa, cupo, marca_modelo, anio,
     telefono, direccion) = taxista
    cursor = conn.execute(
        """
        INSERT INTO Taxistas (
            dueno_id, nombre, placa, telefono_whatsapp, fecha_ingreso, activo,
            cedula, numero_licencia, tipo_licencia, vencimiento_licencia,
            marca_modelo, anio, cupo, direccion
        )
        VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (dueno_id, nombre, placa, telefono, fecha_ingreso, cedula, cedula,
         tipo, vencimiento, marca_modelo, anio, cupo, direccion),
    )
    return cursor.lastrowid


def _crear_flota(conn, dueno_id, nombre, telefono, cuota, lunes, usuarios, taxistas):
    """usuarios = ((id_dueno, usuario, nombre_real), (id_cobrador, usuario, nombre_real))."""
    (id_dueno, usuario_dueno, nombre_dueno), (id_cobrador, usuario_cobrador, nombre_cobrador) = usuarios
    conn.execute(
        "INSERT INTO Duenos (id, nombre, telefono) VALUES (?, ?, ?)",
        (dueno_id, nombre, telefono),
    )
    _insertar_usuario(conn, id_dueno, dueno_id, usuario_dueno, "123", "DUENO", nombre_dueno)
    _insertar_usuario(
        conn, id_cobrador, dueno_id, usuario_cobrador, "123", "COBRADOR", nombre_cobrador
    )
    conn.execute(
        "INSERT INTO HistorialCuotas (dueno_id, monto, vigente_desde, modificado_por) "
        "VALUES (?, ?, ?, ?)",
        (dueno_id, cuota, lunes.isoformat(), id_dueno),
    )
    return [_insertar_taxista(conn, dueno_id, t, lunes.isoformat()) for t in taxistas]


def _registrar_pago(conn, taxista_id, cobrador_id, fecha, monto):
    conn.execute(
        "INSERT INTO Pagos (taxista_id, registrado_por, fecha_cuota, monto) "
        "VALUES (?, ?, ?, ?)",
        (taxista_id, cobrador_id, fecha.isoformat(), monto),
    )


def poblar():
    inicializar_db()
    conn = get_connection()
    try:
        for tabla in TABLAS_A_LIMPIAR:
            conn.execute(f"DELETE FROM {tabla}")

        hoy = date.today()
        lunes = hoy - timedelta(days=hoy.weekday())

        _insertar_usuario(
            conn, 1, None, "admin", "admin123", "SUPER_ADMIN", "Administrador General"
        )

        taxistas_1 = [ROGELIO] + _generar_taxistas(
            NOMBRES_FLOTA_1, DIRECCIONES_FLOTA_1, "8", "T", "8T", 700
        )
        ids_1 = _crear_flota(
            conn, 1, "Flota Panamá", "50761111111", 6.0, lunes,
            ((2, "dueno", "Amir Reyes"), (3, "cobrador", "Carlos Gómez")), taxistas_1,
        )

        taxistas_2 = _generar_taxistas(
            NOMBRES_FLOTA_2, DIRECCIONES_FLOTA_2, "3", "C", "3C", 300
        )
        ids_2 = _crear_flota(
            conn, 2, "Flota Colón", "50762222222", 10.0, lunes,
            ((4, "dueno2", "Ernesto Vargas"), (5, "cobrador2", "Diana Solís")), taxistas_2,
        )

        rogelio_id = ids_1[0]
        _registrar_pago(conn, rogelio_id, 3, lunes, 6.0)
        _registrar_pago(conn, rogelio_id, 3, lunes + timedelta(days=1), 6.0)
        _registrar_pago(conn, ids_2[0], 5, lunes, 10.0)

        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    poblar()
    print("Base de datos poblada para la demo.")
    print("Super Admin: admin / admin123")
    print("Flota Panamá: dueno / 123, cobrador / 123 (10 taxistas, cuota $6.00)")
    print("Flota Colón:  dueno2 / 123, cobrador2 / 123 (10 taxistas, cuota $10.00)")
