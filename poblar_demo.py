from db import get_connection, inicializar_db
from seguridad import hashear_contrasena

inicializar_db()
conn = get_connection()

# Limpiar tablas para evitar duplicados en pruebas
conn.execute("DELETE FROM Sesiones")
conn.execute("DELETE FROM Invitaciones")
conn.execute("DELETE FROM Pagos")
conn.execute("DELETE FROM SolicitudesDomingo")
conn.execute("DELETE FROM Taxistas")
conn.execute("DELETE FROM HistorialCuotas")
conn.execute("DELETE FROM Configuracion")
conn.execute("DELETE FROM Usuarios")
conn.execute("DELETE FROM Duenos")
conn.execute("DELETE FROM ConfiguracionGlobal")
conn.commit()

# 1. Crear Super Admin único, Dueño y Cobrador
conn.execute(
    "INSERT INTO Duenos (id, nombre, telefono) VALUES (1, 'Flota Panama', '50761111111')"
)
conn.execute(
    """
    INSERT INTO Usuarios
        (id, dueno_id, nombre_usuario, contrasena_hash, rol)
    VALUES (1, NULL, 'admin', ?, 'SUPER_ADMIN')
    """,
    (hashear_contrasena("admin123"),),
)
conn.execute(
    """
    INSERT INTO Usuarios
        (id, dueno_id, nombre_usuario, contrasena_hash, rol)
    VALUES (2, 1, 'cobrador', ?, 'COBRADOR')
    """,
    (hashear_contrasena("123"),),
)
conn.execute(
    """
    INSERT INTO Usuarios
        (id, dueno_id, nombre_usuario, contrasena_hash, rol)
    VALUES (3, 1, 'dueno', ?, 'DUENO')
    """,
    (hashear_contrasena("123"),),
)
conn.execute(
    "INSERT INTO ConfiguracionGlobal (clave, valor) VALUES ('telefono_soporte', '50760000000')"
)
conn.execute(
    """
    INSERT INTO HistorialCuotas
        (dueno_id, monto, vigente_desde, modificado_por)
    VALUES (1, 15.0, '2026-11-30', 2)
    """
)

# 2. Crear Taxistas (Agregando la placa obligatoria)
conn.execute(
    """
    INSERT INTO Taxistas
        (id, dueno_id, nombre, placa, fecha_ingreso)
    VALUES (1, 1, 'Juan Perez', 'ABC-123', '2026-11-30')
    """
)
conn.execute(
    """
    INSERT INTO Taxistas
        (id, dueno_id, nombre, placa, fecha_ingreso)
    VALUES (2, 1, 'Pedro Gomez', 'XYZ-789', '2026-11-30')
    """
)

# 3. Simular pagos (Fecha de hoy en el sistema: 2026-12-05)
conn.execute(
    """
    INSERT INTO Pagos (taxista_id, registrado_por, fecha_cuota, monto)
    VALUES (1, 2, '2026-11-30', 15.0)
    """
)
conn.execute(
    """
    INSERT INTO Pagos (taxista_id, registrado_por, fecha_cuota, monto)
    VALUES (1, 2, '2026-12-01', 15.0)
    """
)
conn.execute(
    """
    INSERT INTO Pagos (taxista_id, registrado_por, fecha_cuota, monto)
    VALUES (1, 2, '2026-12-02', 15.0)
    """
)

# Pedro Gomez paga toda la semana (Lunes a Sabado)
for dia in [
    "2026-11-30",
    "2026-12-01",
    "2026-12-02",
    "2026-12-03",
    "2026-12-04",
    "2026-12-05",
]:
    conn.execute(
        """
        INSERT INTO Pagos (taxista_id, registrado_por, fecha_cuota, monto)
        VALUES (2, 2, ?, 15.0)
        """,
        (dia,),
    )

# 4. Pedro Gomez solicita el domingo 6 de dic
conn.execute(
    """
    INSERT INTO SolicitudesDomingo (taxista_id, fecha_domingo, estado)
    VALUES (2, '2026-12-06', 'PENDIENTE')
    """
)

conn.commit()
conn.close()
print("Base de datos poblada con éxito para la demo.")
print("Super Admin: admin / admin123")
