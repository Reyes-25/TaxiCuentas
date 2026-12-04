import sqlite3
from datetime import datetime, timedelta

from db import get_connection


def _cuota_vigente(cuotas, dia):
    """Devuelve el monto de cuota vigente para un día según el historial."""
    monto = 0.0
    for fila in cuotas:
        if datetime.strptime(fila["vigente_desde"], "%Y-%m-%d").date() <= dia:
            monto = fila["monto"]
        else:
            break
    return monto


def registrar_pago(conn, usuario_id, taxista_id, fecha_cuota, monto):
    """Registra un pago de cuota, validando que el taxista pertenezca a la flota del usuario."""
    if monto is None or monto <= 0:
        raise ValueError("El monto del pago debe ser mayor a cero.")

    usuario = conn.execute(
        "SELECT dueno_id FROM Usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise ValueError("Usuario no encontrado.")

    taxista = conn.execute(
        "SELECT dueno_id FROM Taxistas WHERE id = ?", (taxista_id,)
    ).fetchone()
    if taxista is None:
        raise ValueError("Taxista no encontrado.")

    if usuario["dueno_id"] != taxista["dueno_id"]:
        raise ValueError("Permiso denegado: el taxista no pertenece a la flota del usuario.")

    conn.execute(
        """
        INSERT INTO Pagos (taxista_id, registrado_por, fecha_cuota, monto)
        VALUES (?, ?, ?, ?)
        """,
        (taxista_id, usuario_id, fecha_cuota, monto),
    )
    conn.commit()
    return True


def calcular_deuda(conn, taxista_id, fecha_actual):
    """Calcula la deuda pendiente del taxista a la fecha indicada."""
    taxista = conn.execute(
        "SELECT dueno_id, fecha_ingreso FROM Taxistas WHERE id = ?", (taxista_id,)
    ).fetchone()
    if taxista is None:
        raise ValueError("Taxista no encontrado.")

    inicio = datetime.strptime(taxista["fecha_ingreso"], "%Y-%m-%d").date()
    fin = datetime.strptime(fecha_actual, "%Y-%m-%d").date()
    if fin < inicio:
        return 0.0

    cuotas = conn.execute(
        """
        SELECT monto, vigente_desde
        FROM HistorialCuotas
        WHERE dueno_id = ?
        ORDER BY vigente_desde ASC, id ASC
        """,
        (taxista["dueno_id"],),
    ).fetchall()

    pagos = conn.execute(
        """
        SELECT fecha_cuota, SUM(monto) AS total
        FROM Pagos
        WHERE taxista_id = ? AND fecha_cuota BETWEEN ? AND ?
        GROUP BY fecha_cuota
        """,
        (taxista_id, inicio.isoformat(), fin.isoformat()),
    ).fetchall()
    pagos_por_dia = {fila["fecha_cuota"]: fila["total"] for fila in pagos}

    total_deuda = 0.0
    dia = inicio
    while dia <= fin:
        if dia.weekday() <= 5:
            cuota = _cuota_vigente(cuotas, dia)
            pagado = pagos_por_dia.get(dia.isoformat(), 0.0)
            total_deuda += max(cuota - pagado, 0.0)
        dia += timedelta(days=1)

    return total_deuda


def esta_paz_y_salvo(conn, taxista_id, fecha_lunes):
    """Indica si el taxista tiene pagadas todas sus cuotas de lunes a sábado en la semana dada."""
    lunes = datetime.strptime(fecha_lunes, "%Y-%m-%d").date()
    if lunes.weekday() != 0:
        raise ValueError("La fecha indicada no es un lunes.")

    sabado = lunes + timedelta(days=5)
    return calcular_deuda(conn, taxista_id, sabado.isoformat()) == 0.0


def solicitar_domingo(conn, taxista_id, fecha_domingo):
    """Crea una solicitud de domingo libre, verificando que la fecha sea domingo y no esté duplicada."""
    fecha = datetime.strptime(fecha_domingo, "%Y-%m-%d").date()
    if fecha.weekday() != 6:
        raise ValueError("La fecha indicada no es un domingo.")

    try:
        conn.execute(
            """
            INSERT INTO SolicitudesDomingo (taxista_id, fecha_domingo, estado)
            VALUES (?, ?, 'PENDIENTE')
            """,
            (taxista_id, fecha_domingo),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if "UNIQUE" in str(exc).upper():
            raise ValueError(
                "Ya existe una solicitud de domingo para ese taxista y fecha."
            ) from exc
        raise

    return True


def aprobar_domingo(conn, usuario_id, solicitud_id):
    """Aprueba una solicitud de domingo si el taxista está en paz y salvo."""
    solicitud = conn.execute(
        """
        SELECT s.taxista_id, s.fecha_domingo, t.dueno_id AS taxista_dueno_id
        FROM SolicitudesDomingo s
        JOIN Taxistas t ON t.id = s.taxista_id
        WHERE s.id = ?
        """,
        (solicitud_id,),
    ).fetchone()
    if solicitud is None:
        raise ValueError("Solicitud no encontrada.")

    usuario = conn.execute(
        "SELECT dueno_id FROM Usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise ValueError("Usuario no encontrado.")

    if usuario["dueno_id"] != solicitud["taxista_dueno_id"]:
        raise ValueError("Permiso denegado: la solicitud no pertenece a su flota.")

    domingo = datetime.strptime(solicitud["fecha_domingo"], "%Y-%m-%d").date()
    lunes = domingo - timedelta(days=6)
    if not esta_paz_y_salvo(conn, solicitud["taxista_id"], lunes.isoformat()):
        raise ValueError("El taxista no está paz y salvo: debe pagar sus deudas primero.")

    conn.execute(
        """
        UPDATE SolicitudesDomingo
        SET estado = 'APROBADA',
            paz_y_salvo_verificado = 1,
            resuelta_por = ?,
            fecha_resolucion = date('now')
        WHERE id = ?
        """,
        (usuario_id, solicitud_id),
    )
    conn.commit()
    return True


def obtener_panel_calendario(conn, dueno_id, fecha_actual):
    """Devuelve el estado del calendario de la flota del dueño a la fecha indicada."""
    fecha = datetime.strptime(fecha_actual, "%Y-%m-%d").date()
    lunes = fecha - timedelta(days=fecha.weekday())
    nombres_dias = [
        "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo",
    ]

    taxistas = conn.execute(
        """
        SELECT id, nombre, telefono_whatsapp, fecha_ingreso
        FROM Taxistas
        WHERE dueno_id = ? AND activo = 1
        ORDER BY nombre
        """,
        (dueno_id,),
    ).fetchall()

    cuotas = conn.execute(
        """
        SELECT monto, vigente_desde
        FROM HistorialCuotas
        WHERE dueno_id = ?
        ORDER BY vigente_desde ASC, id ASC
        """,
        (dueno_id,),
    ).fetchall()

    panel = []
    for taxista in taxistas:
        pagos = conn.execute(
            """
            SELECT fecha_cuota, SUM(monto) AS total
            FROM Pagos
            WHERE taxista_id = ? AND fecha_cuota BETWEEN ? AND ?
            GROUP BY fecha_cuota
            """,
            (taxista["id"], lunes.isoformat(), (lunes + timedelta(days=6)).isoformat()),
        ).fetchall()
        pagos_por_dia = {fila["fecha_cuota"]: fila["total"] for fila in pagos}

        solicitudes = conn.execute(
            """
            SELECT fecha_domingo
            FROM SolicitudesDomingo
            WHERE taxista_id = ? AND estado = 'APROBADA' AND fecha_domingo BETWEEN ? AND ?
            """,
            (taxista["id"], lunes.isoformat(), (lunes + timedelta(days=6)).isoformat()),
        ).fetchall()
        dias_libres = {fila["fecha_domingo"] for fila in solicitudes}

        ingreso = datetime.strptime(taxista["fecha_ingreso"], "%Y-%m-%d").date()
        dias = {}
        for i, nombre_dia in enumerate(nombres_dias):
            dia = lunes + timedelta(days=i)
            clave = dia.isoformat()

            if clave in dias_libres:
                dias[nombre_dia] = "libre"
            elif dia < ingreso:
                dias[nombre_dia] = "verde"
            else:
                cuota = _cuota_vigente(cuotas, dia) if dia.weekday() <= 5 else 0.0
                pagado = pagos_por_dia.get(clave, 0.0)
                dias[nombre_dia] = "verde" if pagado >= cuota else "rojo"

        panel.append(
            {
                "nombre": taxista["nombre"],
                "telefono_whatsapp": taxista["telefono_whatsapp"],
                "deuda": calcular_deuda(conn, taxista["id"], fecha_actual),
                "dias": dias,
            }
        )

    return panel
