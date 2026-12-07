import math
import sqlite3
from datetime import datetime, timedelta

from db import get_connection

EPSILON = 1e-9


def _parse_fecha(fecha_texto):
    """Valida y convierte una fecha AAAA-MM-DD a objeto date."""
    try:
        return datetime.strptime(fecha_texto, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValueError("La fecha de la cuota debe tener formato AAAA-MM-DD.")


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
    """Registra un pago de cuota, validando permiso y evitando duplicados."""
    try:
        monto = float(monto)
    except (TypeError, ValueError):
        raise ValueError("El monto del pago debe ser un numero valido.")

    if not math.isfinite(monto) or monto <= 0:
        raise ValueError("El monto del pago debe ser mayor a cero.")

    fecha = _parse_fecha(fecha_cuota)
    fecha_texto = fecha.isoformat()

    usuario = conn.execute(
        "SELECT dueno_id FROM Usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise ValueError("Usuario no encontrado.")

    taxista = conn.execute(
        "SELECT dueno_id, fecha_ingreso FROM Taxistas WHERE id = ?", (taxista_id,)
    ).fetchone()
    if taxista is None:
        raise ValueError("Taxista no encontrado.")

    if usuario["dueno_id"] != taxista["dueno_id"]:
        raise ValueError("Permiso denegado: el taxista no pertenece a la flota del usuario.")

    inicio = _parse_fecha(taxista["fecha_ingreso"])
    if fecha < inicio:
        raise ValueError("La fecha de la cuota es anterior al ingreso del taxista.")

    cuotas = conn.execute(
        """
        SELECT monto, vigente_desde
        FROM HistorialCuotas
        WHERE dueno_id = ?
        ORDER BY vigente_desde ASC, id ASC
        """,
        (taxista["dueno_id"],),
    ).fetchall()

    fin = max(fecha, datetime.now().date())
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

    cuota_click = _cuota_vigente(cuotas, fecha)
    pagado_click = pagos_por_dia.get(fecha_texto, 0.0)
    if cuota_click > 0 and pagado_click >= cuota_click - EPSILON:
        raise ValueError("El taxista ya pago la cuota de esa fecha.")

    pendientes = {}
    dia = inicio
    while dia <= fin:
        if dia.weekday() <= 5:
            cuota = _cuota_vigente(cuotas, dia)
            pagado = pagos_por_dia.get(dia.isoformat(), 0.0)
            pendiente = cuota - pagado
            if pendiente > EPSILON:
                pendientes[dia] = pendiente
        dia += timedelta(days=1)

    if not pendientes:
        raise ValueError("El taxista no tiene cuotas pendientes.")

    restante = monto
    asignaciones = []

    def aplicar_a(dia_pago):
        nonlocal restante
        pendiente = pendientes.get(dia_pago, 0.0)
        aplicado = min(restante, pendiente)
        if aplicado > EPSILON:
            asignaciones.append((dia_pago.isoformat(), aplicado))
            pendientes[dia_pago] = pendiente - aplicado
            restante -= aplicado

    # Prioriza el día seleccionado y luego aplica el excedente a la deuda más antigua.
    aplicar_a(fecha)
    for dia_pendiente in sorted(pendientes):
        if restante <= EPSILON:
            break
        aplicar_a(dia_pendiente)

    if restante > EPSILON:
        raise ValueError("El monto del pago excede la deuda pendiente del taxista.")

    for fecha_asignada, monto_asignado in asignaciones:
        conn.execute(
            """
            INSERT INTO Pagos (taxista_id, registrado_por, fecha_cuota, monto)
            VALUES (?, ?, ?, ?)
            """,
            (taxista_id, usuario_id, fecha_asignada, monto_asignado),
        )
    conn.commit()
    return True


def registrar_taxista(conn, usuario_id, nombre, placa, telefono_whatsapp):
    """Registra un taxista activo en la flota del usuario indicado."""
    if not nombre or not str(nombre).strip():
        raise ValueError("El nombre del taxista es obligatorio.")
    if not placa or not str(placa).strip():
        raise ValueError("La placa del taxista es obligatoria.")

    usuario = conn.execute(
        "SELECT dueno_id FROM Usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise ValueError("Usuario no encontrado.")
    if usuario["dueno_id"] is None:
        raise ValueError("Permiso denegado: el usuario no pertenece a una flota.")

    fecha_ingreso = datetime.now().strftime("%Y-%m-%d")
    conn.execute(
        """
        INSERT INTO Taxistas (dueno_id, nombre, placa, telefono_whatsapp, fecha_ingreso, activo)
        VALUES (?, ?, ?, ?, ?, 1)
        """,
        (
            usuario["dueno_id"],
            str(nombre).strip(),
            str(placa).strip(),
            str(telefono_whatsapp).strip() if telefono_whatsapp else None,
            fecha_ingreso,
        ),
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


def obtener_panel_calendario(conn, dueno_id, fecha_actual, hora_actual=None):
    """Devuelve el estado del calendario de la flota del dueño a la fecha indicada."""
    fecha = datetime.strptime(fecha_actual, "%Y-%m-%d").date()
    hoy = fecha
    if hora_actual is None:
        hora_actual_texto = datetime.now().strftime("%H:%M")
    elif isinstance(hora_actual, datetime):
        hoy = hora_actual.date()
        hora_actual_texto = hora_actual.strftime("%H:%M")
    else:
        hora_actual_texto = str(hora_actual)

    try:
        hora_actual_dt = datetime.strptime(hora_actual_texto, "%H:%M").time()
    except (TypeError, ValueError):
        hora_actual_dt = datetime.strptime(
            datetime.now().strftime("%H:%M"), "%H:%M"
        ).time()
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

    configuracion = conn.execute(
        "SELECT hora_tope FROM Configuracion WHERE dueno_id = ?", (dueno_id,)
    ).fetchone()
    hora_tope_texto = configuracion["hora_tope"] if configuracion else "18:00"
    try:
        hora_tope = datetime.strptime(hora_tope_texto or "18:00", "%H:%M").time()
    except (TypeError, ValueError):
        hora_tope = datetime.strptime("18:00", "%H:%M").time()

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
            elif dia > hoy:
                dias[nombre_dia] = "gris"
            elif dia < ingreso:
                dias[nombre_dia] = "verde"
            elif dia.weekday() == 6:
                en_paz_y_salvo = esta_paz_y_salvo(
                    conn, taxista["id"], lunes.isoformat()
                )
                dias[nombre_dia] = "verde" if en_paz_y_salvo else "rojo"
            else:
                cuota = _cuota_vigente(cuotas, dia)
                pagado = pagos_por_dia.get(clave, 0.0)
                if pagado >= cuota:
                    dias[nombre_dia] = "verde"
                elif dia == hoy and hora_actual_dt < hora_tope:
                    dias[nombre_dia] = "amarillo"
                else:
                    dias[nombre_dia] = "rojo"

        panel.append(
            {
                "taxista_id": taxista["id"],
                "nombre": taxista["nombre"],
                "telefono_whatsapp": taxista["telefono_whatsapp"],
                "deuda": calcular_deuda(conn, taxista["id"], fecha_actual),
                "dias": dias,
            }
        )

    return panel
