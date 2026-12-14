import math
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from db import get_connection
from seguridad import generar_token, hash_token, hashear_contrasena

EPSILON = 1e-9
MOTIVO_ACUERDO_REGISTRO_TARDIO = "Acuerdo de registro tardío"


def marcar_cambio(conn):
    conn.execute(
        "UPDATE EstadoSistema SET ultima_actualizacion = datetime('now') WHERE id = 1"
    )
    conn.commit()


def _expira_en(horas):
    return (datetime.now(timezone.utc) + timedelta(hours=horas)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def _normalizar_telefono(telefono, obligatorio=False):
    digitos = re.sub(r"\D", "", str(telefono or ""))
    if not digitos and not obligatorio:
        return None
    if len(digitos) < 8:
        raise ValueError("El teléfono de WhatsApp debe tener al menos 8 dígitos.")
    return digitos


def _verificar_superadmin(conn, usuario_id):
    usuario = conn.execute(
        "SELECT rol FROM Usuarios WHERE id = ? AND activo = 1", (usuario_id,)
    ).fetchone()
    if usuario is None or usuario["rol"] != "SUPER_ADMIN":
        raise ValueError(
            "Permiso denegado: se requiere un Super Administrador activo."
        )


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


def _dias_exonerados(conn, taxista_id, desde, hasta):
    """Fechas (AAAA-MM-DD) con exoneración aprobada del taxista en el rango dado."""
    filas = conn.execute(
        """
        SELECT fecha
        FROM Exoneraciones
        WHERE taxista_id = ? AND aprobado_por IS NOT NULL AND fecha BETWEEN ? AND ?
        """,
        (taxista_id, desde.isoformat(), hasta.isoformat()),
    ).fetchall()
    return {fila["fecha"] for fila in filas}


def _estados_exoneracion(conn, taxista_id, desde, hasta):
    """Mapea cada día aprobado al estado visual que le corresponde."""
    filas = conn.execute(
        """
        SELECT fecha, motivo
        FROM Exoneraciones
        WHERE taxista_id = ? AND aprobado_por IS NOT NULL AND fecha BETWEEN ? AND ?
        """,
        (taxista_id, desde.isoformat(), hasta.isoformat()),
    ).fetchall()
    return {
        fila["fecha"]: (
            "acuerdo_ingreso"
            if str(fila["motivo"] or "").strip() == MOTIVO_ACUERDO_REGISTRO_TARDIO
            else "exonerado"
        )
        for fila in filas
    }


def registrar_pago(
    conn, usuario_id, taxista_id, fecha_cuota, monto,
    saldar_deuda=False, exigir_cuota_completa=False,
):
    """Registra un pago de cuota, validando permiso y evitando duplicados.

    Con `saldar_deuda=True`, si la cuota de `fecha_cuota` ya está pagada el pago
    se aplica desde la cuota pendiente más antigua en lugar de fallar.
    Con `exigir_cuota_completa=True` se rechazan los pagos parciales: deben
    pedirse como abono para que el dueño los apruebe.
    """
    try:
        monto = float(monto)
    except (TypeError, ValueError):
        raise ValueError("El monto del pago debe ser un numero valido.")

    if not math.isfinite(monto) or monto <= 0:
        raise ValueError("El monto del pago debe ser mayor a cero.")

    fecha = _parse_fecha(fecha_cuota)
    fecha_texto = fecha.isoformat()

    usuario = conn.execute(
        "SELECT dueno_id, rol FROM Usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise ValueError("Usuario no encontrado.")

    taxista = conn.execute(
        "SELECT dueno_id, fecha_ingreso FROM Taxistas WHERE id = ?", (taxista_id,)
    ).fetchone()
    if taxista is None:
        raise ValueError("Taxista no encontrado.")

    if (
        usuario["rol"] != "SUPER_ADMIN"
        and usuario["dueno_id"] != taxista["dueno_id"]
    ):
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
    exonerados = _dias_exonerados(conn, taxista_id, inicio, fin)

    cuota_click = _cuota_vigente(cuotas, fecha)
    pagado_click = pagos_por_dia.get(fecha_texto, 0.0)
    if cuota_click > 0 and pagado_click >= cuota_click - EPSILON:
        if not saldar_deuda:
            raise ValueError("El taxista ya pago la cuota de esa fecha.")
        fecha_pendiente = _primera_fecha_pendiente(conn, taxista_id, fin)
        if fecha_pendiente is None:
            raise ValueError("El taxista no tiene cuotas pendientes.")
        fecha = _parse_fecha(fecha_pendiente)
        fecha_texto = fecha_pendiente

    pendientes = {}
    dia = inicio
    while dia <= fin:
        if dia.weekday() <= 5 and dia.isoformat() not in exonerados:
            cuota = _cuota_vigente(cuotas, dia)
            pagado = pagos_por_dia.get(dia.isoformat(), 0.0)
            pendiente = cuota - pagado
            if pendiente > EPSILON:
                pendientes[dia] = pendiente
        dia += timedelta(days=1)

    if not pendientes:
        raise ValueError("El taxista no tiene cuotas pendientes.")

    if exigir_cuota_completa:
        objetivo = fecha if pendientes.get(fecha, 0.0) > EPSILON else min(pendientes)
        if monto < pendientes[objetivo] - EPSILON:
            raise ValueError(
                "Un pago parcial debe solicitarse como abono para que el dueño lo apruebe."
            )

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
    marcar_cambio(conn)
    return True


def registrar_taxista(
    conn, usuario_id, nombre, placa, telefono_whatsapp, dueno_id=None,
    cedula=None, numero_licencia=None, tipo_licencia=None,
    vencimiento_licencia=None, marca_modelo=None, anio=None, cupo=None,
    direccion=None, paga_dia_actual=None,
):
    """Registra un taxista activo en la flota del usuario indicado.

    Con `paga_dia_actual=True` el taxista debe la cuota de hoy. Con
    `paga_dia_actual=False` se registra hoy y se exonera el día por acuerdo
    de registro tardío. Sin valor explícito, su ingreso queda para mañana.
    """
    placa = str(placa).strip().upper() if placa else ""
    cupo = str(cupo).strip().upper() if cupo else ""

    if not nombre or not str(nombre).strip():
        raise ValueError("El nombre del taxista es obligatorio.")
    if not placa:
        raise ValueError("La placa del taxista es obligatoria.")

    obligatorios = {
        "La cédula": cedula,
        "El número de licencia": numero_licencia,
        "El tipo de licencia": tipo_licencia,
        "El vencimiento de la licencia": vencimiento_licencia,
        "La marca y modelo": marca_modelo,
        "El cupo": cupo,
    }
    for etiqueta, valor in obligatorios.items():
        if not valor or not str(valor).strip():
            raise ValueError(f"{etiqueta} del taxista es obligatorio.")

    try:
        vencimiento_licencia = _parse_fecha(str(vencimiento_licencia).strip()).isoformat()
    except ValueError:
        raise ValueError("El vencimiento de la licencia debe tener formato AAAA-MM-DD.")
    try:
        anio = int(anio)
    except (TypeError, ValueError):
        raise ValueError("El año del vehículo debe ser un número válido.")
    if anio < 1900 or anio > datetime.now().year + 1:
        raise ValueError("El año del vehículo no es válido.")

    direccion = str(direccion).strip() if direccion else None
    if direccion is not None and len(direccion) > 150:
        raise ValueError("La dirección no puede superar los 150 caracteres.")

    usuario = conn.execute(
        "SELECT dueno_id, rol FROM Usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise ValueError("Usuario no encontrado.")

    if usuario["rol"] == "SUPER_ADMIN":
        if dueno_id is None:
            raise ValueError("Seleccione la flota donde se registrará el taxista.")
        try:
            dueno_destino = int(dueno_id)
        except (TypeError, ValueError):
            raise ValueError("La flota indicada no es válida.")
        dueno = conn.execute(
            "SELECT id FROM Duenos WHERE id = ? AND activo = 1", (dueno_destino,)
        ).fetchone()
        if dueno is None:
            raise ValueError("La flota indicada no existe o está bloqueada.")
    else:
        if usuario["dueno_id"] is None:
            raise ValueError("Permiso denegado: el usuario no pertenece a una flota.")
        dueno_destino = usuario["dueno_id"]

    fecha_ingreso = datetime.now().date()
    crear_exoneracion_tardia = paga_dia_actual is not None and not paga_dia_actual
    if paga_dia_actual is None:
        fecha_ingreso += timedelta(days=1)
    fecha_ingreso_texto = fecha_ingreso.strftime("%Y-%m-%d")
    try:
        cursor = conn.execute(
            """
            INSERT INTO Taxistas (
                dueno_id, nombre, placa, telefono_whatsapp, fecha_ingreso, activo,
                cedula, numero_licencia, tipo_licencia, vencimiento_licencia,
                marca_modelo, anio, cupo, direccion
            )
            VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dueno_destino,
                str(nombre).strip(),
                placa,
                str(telefono_whatsapp).strip() if telefono_whatsapp else None,
                fecha_ingreso_texto,
                str(cedula).strip(),
                str(numero_licencia).strip(),
                str(tipo_licencia).strip(),
                vencimiento_licencia,
                str(marca_modelo).strip(),
                anio,
                cupo,
                direccion,
            ),
        )
        if crear_exoneracion_tardia:
            conn.execute(
                """
                INSERT INTO Exoneraciones
                    (taxista_id, fecha, motivo, aprobado_por, fecha_aprobacion)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    cursor.lastrowid,
                    fecha_ingreso_texto,
                    MOTIVO_ACUERDO_REGISTRO_TARDIO,
                    usuario_id,
                    fecha_ingreso_texto,
                ),
            )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if "UNIQUE" in str(exc).upper():
            raise ValueError(
                "Ya existe un taxista con esa cédula, licencia o cupo."
            ) from exc
        raise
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
    exonerados = _dias_exonerados(conn, taxista_id, inicio, fin)

    total_deuda = 0.0
    dia = inicio
    while dia <= fin:
        if dia < inicio:
            dia += timedelta(days=1)
            continue
        if dia.isoformat() in exonerados:
            dia += timedelta(days=1)
            continue
        if dia.weekday() <= 5:
            cuota = _cuota_vigente(cuotas, dia)
            pagado = pagos_por_dia.get(dia.isoformat(), 0.0)
            total_deuda += max(cuota - pagado, 0.0)
        dia += timedelta(days=1)

    return total_deuda


def obtener_lista_duenos(conn):
    """Devuelve cada dueño con su cantidad de taxistas activos y deuda total."""
    fecha_actual = datetime.now().date().isoformat()
    duenos = conn.execute(
        """
        SELECT
            d.id,
            d.nombre,
            d.telefono,
            d.activo,
            COUNT(t.id) AS total_taxistas,
            (
                SELECT u.nombre_usuario
                FROM Usuarios u
                WHERE u.dueno_id = d.id AND u.rol = 'DUENO'
                ORDER BY u.id
                LIMIT 1
            ) AS usuario
        FROM Duenos d
        LEFT JOIN Taxistas t
            ON t.dueno_id = d.id AND t.activo = 1
        GROUP BY d.id, d.nombre, d.telefono, d.activo
        ORDER BY d.id
        """
    ).fetchall()

    resultado = []
    for dueno in duenos:
        taxistas = conn.execute(
            "SELECT id FROM Taxistas WHERE dueno_id = ? AND activo = 1",
            (dueno["id"],),
        ).fetchall()
        deuda_total = sum(
            calcular_deuda(conn, taxista["id"], fecha_actual)
            for taxista in taxistas
        )
        resultado.append(
            {
                "id": dueno["id"],
                "nombre": dueno["nombre"],
                "telefono": dueno["telefono"] or "",
                "activo": bool(dueno["activo"]),
                "usuario": dueno["usuario"] or "",
                "total_taxistas": dueno["total_taxistas"],
                "deuda_total": round(float(deuda_total), 2),
            }
        )
    return resultado


def crear_invitacion_registro(
    conn, admin_id, nombre, telefono, dueno_id=None
):
    """Crea un dueño nuevo o regenera su enlace de registro."""
    _verificar_superadmin(conn, admin_id)

    nombre = str(nombre or "").strip()
    if not nombre:
        raise ValueError("El nombre de la flota o del dueño es obligatorio.")
    telefono = _normalizar_telefono(telefono, obligatorio=True)

    if dueno_id is None:
        cursor = conn.execute(
            "INSERT INTO Duenos (nombre, telefono, activo) VALUES (?, ?, 1)",
            (nombre, telefono),
        )
        dueno_id = cursor.lastrowid
    else:
        try:
            dueno_id = int(dueno_id)
        except (TypeError, ValueError):
            raise ValueError("El dueño indicado no es válido.")

        dueno = conn.execute(
            "SELECT id FROM Duenos WHERE id = ?", (dueno_id,)
        ).fetchone()
        if dueno is None:
            raise ValueError("Dueño no encontrado.")
        ya_tiene_cuenta = conn.execute(
            """
            SELECT id FROM Usuarios
            WHERE dueno_id = ? AND rol = 'DUENO'
            LIMIT 1
            """,
            (dueno_id,),
        ).fetchone()
        if ya_tiene_cuenta is not None:
            raise ValueError(
                "El dueño ya tiene una cuenta. Use la opción de recuperación."
            )
        conn.execute(
            "UPDATE Duenos SET nombre = ?, telefono = ?, activo = 1 WHERE id = ?",
            (nombre, telefono, dueno_id),
        )

    conn.execute(
        "UPDATE Invitaciones SET usado = 1 WHERE dueno_id = ? AND usado = 0",
        (dueno_id,),
    )

    token = generar_token()
    expira = _expira_en(24 * 7)
    conn.execute(
        """
        INSERT INTO Invitaciones (token_hash, dueno_id, tipo, fecha_expiracion)
        VALUES (?, ?, 'REGISTRO', ?)
        """,
        (hash_token(token), dueno_id, expira),
    )
    conn.commit()
    return {
        "dueno_id": dueno_id,
        "nombre": nombre,
        "telefono": telefono,
        "tipo": "REGISTRO",
        "token": token,
        "expira_en": expira,
    }


def generar_invitacion_recuperacion(conn, admin_id, dueno_id):
    """Genera un enlace de un solo uso para recuperar o cambiar el acceso."""
    _verificar_superadmin(conn, admin_id)

    try:
        dueno_id = int(dueno_id)
    except (TypeError, ValueError):
        raise ValueError("El dueño indicado no es válido.")

    dueno = conn.execute(
        "SELECT id, nombre, telefono FROM Duenos WHERE id = ?", (dueno_id,)
    ).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    usuario = conn.execute(
        """
        SELECT id, nombre_usuario
        FROM Usuarios
        WHERE dueno_id = ? AND rol = 'DUENO' AND activo = 1
        ORDER BY id
        LIMIT 1
        """,
        (dueno_id,),
    ).fetchone()
    if usuario is None:
        raise ValueError("El dueño todavía no tiene una cuenta registrada.")

    conn.execute(
        "UPDATE Invitaciones SET usado = 1 WHERE dueno_id = ? AND usado = 0",
        (dueno_id,),
    )
    token = generar_token()
    expira = _expira_en(24)
    conn.execute(
        """
        INSERT INTO Invitaciones (token_hash, dueno_id, tipo, fecha_expiracion)
        VALUES (?, ?, 'RECUPERACION', ?)
        """,
        (hash_token(token), dueno_id, expira),
    )
    conn.commit()
    return {
        "dueno_id": dueno_id,
        "nombre": dueno["nombre"],
        "telefono": dueno["telefono"] or "",
        "usuario": usuario["nombre_usuario"],
        "tipo": "RECUPERACION",
        "token": token,
        "expira_en": expira,
    }


def obtener_invitacion(conn, token):
    """Devuelve una invitación válida a partir de su token plano."""
    if not token:
        return None

    fila = conn.execute(
        """
        SELECT
            i.dueno_id,
            i.tipo,
            i.fecha_expiracion,
            d.nombre,
            d.telefono,
            (
                SELECT u.nombre_usuario
                FROM Usuarios u
                WHERE u.dueno_id = d.id AND u.rol = 'DUENO'
                ORDER BY u.id
                LIMIT 1
            ) AS usuario
        FROM Invitaciones i
        JOIN Duenos d ON d.id = i.dueno_id
        WHERE i.token_hash = ?
          AND i.usado = 0
          AND datetime(i.fecha_expiracion) > datetime('now')
        """,
        (hash_token(token),),
    ).fetchone()
    if fila is None:
        return None

    return {
        "dueno_id": fila["dueno_id"],
        "nombre": fila["nombre"],
        "telefono": fila["telefono"] or "",
        "usuario": fila["usuario"] or "",
        "tipo": fila["tipo"],
        "expira_en": fila["fecha_expiracion"],
    }


def registrar_desde_invitacion(
    conn, token, nombre_usuario, contrasena, telefono=None, nombre=None
):
    """Completa el registro inicial o la recuperación de un dueño."""
    invitacion = obtener_invitacion(conn, token)
    if invitacion is None:
        raise ValueError("El enlace no es válido o ya expiró.")

    nombre = str(nombre or "").strip() or None
    if nombre is not None and len(nombre) > 80:
        raise ValueError("El nombre no puede superar los 80 caracteres.")

    nombre_usuario = str(nombre_usuario or "").strip()
    if len(nombre_usuario) < 3 or len(nombre_usuario) > 40:
        raise ValueError("El usuario debe tener entre 3 y 40 caracteres.")
    if " " in nombre_usuario:
        raise ValueError("El usuario no puede contener espacios.")

    if not isinstance(contrasena, str) or len(contrasena) < 6:
        raise ValueError("La contraseña debe tener al menos 6 caracteres.")

    telefono = _normalizar_telefono(
        telefono if telefono is not None else invitacion["telefono"],
        obligatorio=True,
    )

    if invitacion["tipo"] == "REGISTRO":
        existente = conn.execute(
            "SELECT id FROM Usuarios WHERE nombre_usuario = ?", (nombre_usuario,)
        ).fetchone()
        if existente is not None:
            raise ValueError("El nombre de usuario ya está en uso.")

        ya_tiene_cuenta = conn.execute(
            """
            SELECT id FROM Usuarios
            WHERE dueno_id = ? AND rol = 'DUENO'
            ORDER BY id
            LIMIT 1
            """,
            (invitacion["dueno_id"],),
        ).fetchone()
        if ya_tiene_cuenta is not None:
            raise ValueError(
                "Este dueño ya tiene una cuenta. Solicite un enlace de recuperación."
            )

        cursor = conn.execute(
            """
            INSERT INTO Usuarios
                (dueno_id, nombre_usuario, nombre, contrasena_hash, rol, activo)
            VALUES (?, ?, ?, ?, 'DUENO', 1)
            """,
            (
                invitacion["dueno_id"],
                nombre_usuario,
                nombre,
                hashear_contrasena(contrasena),
            ),
        )
        usuario_id = cursor.lastrowid
    else:
        usuario = conn.execute(
            """
            SELECT id, nombre_usuario FROM Usuarios
            WHERE dueno_id = ? AND rol = 'DUENO'
            ORDER BY id
            LIMIT 1
            """,
            (invitacion["dueno_id"],),
        ).fetchone()
        if usuario is None:
            raise ValueError("El dueño todavía no tiene una cuenta registrada.")

        existente = conn.execute(
            "SELECT id FROM Usuarios WHERE nombre_usuario = ?", (nombre_usuario,)
        ).fetchone()
        if existente is not None and existente["id"] != usuario["id"]:
            raise ValueError("El nombre de usuario ya está en uso.")

        usuario_id = usuario["id"]
        conn.execute(
            """
            UPDATE Usuarios
            SET contrasena_hash = ?, nombre_usuario = ?, activo = 1,
                nombre = COALESCE(?, nombre)
            WHERE id = ?
            """,
            (hashear_contrasena(contrasena), nombre_usuario, nombre, usuario_id),
        )
        conn.execute("DELETE FROM Sesiones WHERE usuario_id = ?", (usuario_id,))

    if invitacion["tipo"] == "REGISTRO":
        conn.execute(
            "UPDATE Duenos SET telefono = ?, activo = 1 WHERE id = ?",
            (telefono, invitacion["dueno_id"]),
        )
    else:
        conn.execute(
            "UPDATE Duenos SET telefono = ? WHERE id = ?",
            (telefono, invitacion["dueno_id"]),
        )
    conn.execute(
        "UPDATE Invitaciones SET usado = 1 WHERE token_hash = ?",
        (hash_token(token),),
    )
    conn.commit()
    return {
        "usuario_id": usuario_id,
        "dueno_id": invitacion["dueno_id"],
        "nombre_usuario": nombre_usuario,
        "nombre": nombre,
        "rol": "DUENO",
    }


def cambiar_estado_dueno(conn, admin_id, dueno_id, activo):
    """Bloquea o desbloquea el acceso de todos los usuarios de un dueño."""
    _verificar_superadmin(conn, admin_id)

    try:
        dueno_id = int(dueno_id)
    except (TypeError, ValueError):
        raise ValueError("El dueño indicado no es válido.")

    dueno = conn.execute("SELECT id FROM Duenos WHERE id = ?", (dueno_id,)).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    nuevo_estado = 1 if activo else 0
    conn.execute(
        "UPDATE Duenos SET activo = ? WHERE id = ?", (nuevo_estado, dueno_id)
    )
    if nuevo_estado == 0:
        conn.execute(
            """
            DELETE FROM Sesiones
            WHERE usuario_id IN (
                SELECT id FROM Usuarios WHERE dueno_id = ?
            )
            """,
            (dueno_id,),
        )
    conn.commit()
    return bool(nuevo_estado)


def obtener_telefono_soporte(conn):
    fila = conn.execute(
        "SELECT valor FROM ConfiguracionGlobal WHERE clave = 'telefono_soporte'"
    ).fetchone()
    return fila["valor"] if fila else ""


def obtener_taxistas_bloqueados(conn, dueno_id):
    """Lista los taxistas inactivos de la flota indicada."""
    try:
        dueno_id = int(dueno_id)
    except (TypeError, ValueError):
        raise ValueError("El dueño indicado no es válido.")

    dueno = conn.execute("SELECT id FROM Duenos WHERE id = ?", (dueno_id,)).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    filas = conn.execute(
        """
        SELECT id, nombre, placa, cupo, telefono_whatsapp, fecha_ingreso
        FROM Taxistas
        WHERE dueno_id = ? AND activo = 0
        ORDER BY nombre, id
        """,
        (dueno_id,),
    ).fetchall()
    return [dict(fila) for fila in filas]


def bloquear_taxista(conn, dueno_id, taxista_id):
    """Desactiva un taxista que pertenece a la flota indicada."""
    try:
        dueno_id = int(dueno_id)
        taxista_id = int(taxista_id)
    except (TypeError, ValueError):
        raise ValueError("El taxista indicado no es válido.")

    dueno = conn.execute("SELECT id FROM Duenos WHERE id = ?", (dueno_id,)).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    cursor = conn.execute(
        "UPDATE Taxistas SET activo = 0 WHERE id = ? AND dueno_id = ?",
        (taxista_id, dueno_id),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        raise ValueError("Taxista no encontrado en su flota.")
    conn.commit()
    marcar_cambio(conn)
    return True


def desbloquear_taxista(conn, dueno_id, taxista_id):
    """Reactiva un taxista bloqueado que pertenece a la flota indicada."""
    try:
        dueno_id = int(dueno_id)
        taxista_id = int(taxista_id)
    except (TypeError, ValueError):
        raise ValueError("El taxista indicado no es válido.")

    dueno = conn.execute("SELECT id FROM Duenos WHERE id = ?", (dueno_id,)).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    cursor = conn.execute(
        "UPDATE Taxistas SET activo = 1 WHERE id = ? AND dueno_id = ?",
        (taxista_id, dueno_id),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        raise ValueError("Taxista no encontrado en su flota.")
    conn.commit()
    marcar_cambio(conn)
    return True


def eliminar_taxista_permanente(conn, dueno_id, taxista_id):
    """Elimina un taxista bloqueado y todos sus registros relacionados."""
    try:
        dueno_id = int(dueno_id)
        taxista_id = int(taxista_id)
    except (TypeError, ValueError):
        raise ValueError("El taxista indicado no es válido.")

    taxista = conn.execute(
        "SELECT id, activo FROM Taxistas WHERE id = ? AND dueno_id = ?",
        (taxista_id, dueno_id),
    ).fetchone()
    if taxista is None:
        raise ValueError("Taxista no encontrado en su flota.")
    if taxista["activo"] != 0:
        raise ValueError(
            "Solo se puede eliminar permanentemente un taxista bloqueado."
        )

    try:
        conn.execute("DELETE FROM Pagos WHERE taxista_id = ?", (taxista_id,))
        conn.execute(
            "DELETE FROM SolicitudesDomingo WHERE taxista_id = ?", (taxista_id,)
        )
        conn.execute(
            "DELETE FROM SolicitudesAbono WHERE taxista_id = ?", (taxista_id,)
        )
        conn.execute(
            "DELETE FROM Exoneraciones WHERE taxista_id = ?", (taxista_id,)
        )
        cursor = conn.execute(
            "DELETE FROM Taxistas WHERE id = ? AND dueno_id = ? AND activo = 0",
            (taxista_id, dueno_id),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            raise ValueError("Taxista no encontrado en su flota.")
        conn.commit()
        marcar_cambio(conn)
    except Exception:
        conn.rollback()
        raise
    return True


def eliminar_flota(conn, dueno_id):
    """Elimina permanentemente una flota y todos sus datos relacionados."""
    try:
        dueno_id = int(dueno_id)
    except (TypeError, ValueError):
        raise ValueError("El dueño indicado no es válido.")

    dueno = conn.execute("SELECT id FROM Duenos WHERE id = ?", (dueno_id,)).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    try:
        conn.execute(
            """
            DELETE FROM Pagos
            WHERE taxista_id IN (SELECT id FROM Taxistas WHERE dueno_id = ?)
               OR registrado_por IN (SELECT id FROM Usuarios WHERE dueno_id = ?)
            """,
            (dueno_id, dueno_id),
        )
        conn.execute(
            """
            DELETE FROM SolicitudesDomingo
            WHERE taxista_id IN (SELECT id FROM Taxistas WHERE dueno_id = ?)
               OR resuelta_por IN (SELECT id FROM Usuarios WHERE dueno_id = ?)
            """,
            (dueno_id, dueno_id),
        )
        conn.execute(
            """
            DELETE FROM SolicitudesAbono
            WHERE taxista_id IN (SELECT id FROM Taxistas WHERE dueno_id = ?)
               OR cobrador_id IN (SELECT id FROM Usuarios WHERE dueno_id = ?)
               OR aprobado_por IN (SELECT id FROM Usuarios WHERE dueno_id = ?)
            """,
            (dueno_id, dueno_id, dueno_id),
        )
        conn.execute(
            """
            DELETE FROM Exoneraciones
            WHERE taxista_id IN (SELECT id FROM Taxistas WHERE dueno_id = ?)
               OR aprobado_por IN (SELECT id FROM Usuarios WHERE dueno_id = ?)
            """,
            (dueno_id, dueno_id),
        )
        conn.execute(
            """
            DELETE FROM HistorialCuotas
            WHERE dueno_id = ?
               OR modificado_por IN (SELECT id FROM Usuarios WHERE dueno_id = ?)
            """,
            (dueno_id, dueno_id),
        )
        conn.execute("DELETE FROM Taxistas WHERE dueno_id = ?", (dueno_id,))
        conn.execute("DELETE FROM Configuracion WHERE dueno_id = ?", (dueno_id,))
        conn.execute(
            """
            DELETE FROM Sesiones
            WHERE usuario_id IN (SELECT id FROM Usuarios WHERE dueno_id = ?)
            """,
            (dueno_id,),
        )
        conn.execute("DELETE FROM Invitaciones WHERE dueno_id = ?", (dueno_id,))
        conn.execute("DELETE FROM Usuarios WHERE dueno_id = ?", (dueno_id,))
        conn.execute("DELETE FROM Duenos WHERE id = ?", (dueno_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return True


def guardar_telefono_soporte(conn, admin_id, telefono):
    _verificar_superadmin(conn, admin_id)
    telefono = _normalizar_telefono(telefono, obligatorio=True)
    conn.execute(
        """
        INSERT INTO ConfiguracionGlobal (clave, valor)
        VALUES ('telefono_soporte', ?)
        ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor
        """,
        (telefono,),
    )
    conn.commit()
    return telefono


def configurar_flota_inicial(
    conn, dueno_id, nombre_flota, tarifa, hora_tope, whatsapp_soporte
):
    """Guarda la configuración inicial de una flota recién registrada."""
    try:
        dueno_id = int(dueno_id)
    except (TypeError, ValueError):
        raise ValueError("El dueño indicado no es válido.")

    nombre_flota = str(nombre_flota or "").strip()
    if not nombre_flota:
        raise ValueError("El nombre de la flota es obligatorio.")
    if len(nombre_flota) > 80:
        raise ValueError("El nombre de la flota no puede superar los 80 caracteres.")

    try:
        tarifa = float(tarifa)
    except (TypeError, ValueError):
        raise ValueError("La tarifa debe ser un número válido.")
    if not math.isfinite(tarifa) or tarifa <= 0:
        raise ValueError("La tarifa debe ser mayor a cero.")

    if not isinstance(hora_tope, str):
        raise ValueError("La hora tope debe tener formato HH:MM.")
    try:
        hora_tope = datetime.strptime(hora_tope, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("La hora tope debe tener formato HH:MM.")

    whatsapp_soporte = _normalizar_telefono(whatsapp_soporte, obligatorio=True)

    dueno = conn.execute("SELECT id FROM Duenos WHERE id = ?", (dueno_id,)).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    usuario = conn.execute(
        """
        SELECT id FROM Usuarios
        WHERE dueno_id = ? AND rol = 'DUENO' AND activo = 1
        ORDER BY id
        LIMIT 1
        """,
        (dueno_id,),
    ).fetchone()
    if usuario is None:
        raise ValueError("No se encontró un usuario dueño para esta flota.")

    vigente_desde = datetime.now().strftime("%Y-%m-%d")
    try:
        conn.execute(
            "UPDATE Duenos SET nombre = ? WHERE id = ?",
            (nombre_flota, dueno_id),
        )
        conn.execute(
            """
            INSERT INTO HistorialCuotas
                (dueno_id, monto, vigente_desde, modificado_por)
            VALUES (?, ?, ?, ?)
            """,
            (dueno_id, tarifa, vigente_desde, usuario["id"]),
        )
        conn.execute(
            """
            INSERT INTO Configuracion (dueno_id, hora_tope, zona_horaria)
            VALUES (?, ?, 'America/Panama')
            ON CONFLICT(dueno_id) DO UPDATE SET hora_tope = excluded.hora_tope
            """,
            (dueno_id, hora_tope),
        )
        conn.execute(
            """
            INSERT INTO ConfiguracionGlobal (clave, valor)
            VALUES ('telefono_soporte', ?)
            ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor
            """,
            (whatsapp_soporte,),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    marcar_cambio(conn)
    return {
        "dueno_id": dueno_id,
        "nombre_flota": nombre_flota,
        "tarifa": tarifa,
        "hora_tope": hora_tope,
        "whatsapp_soporte": whatsapp_soporte,
    }


def cambiar_tarifa(conn, dueno_id, nueva_tarifa):
    """Inserta una nueva tarifa vigente desde hoy para la flota indicada."""
    try:
        dueno_id = int(dueno_id)
    except (TypeError, ValueError):
        raise ValueError("El dueño indicado no es válido.")

    try:
        nueva_tarifa = float(nueva_tarifa)
    except (TypeError, ValueError):
        raise ValueError("La tarifa debe ser un número válido.")
    if not math.isfinite(nueva_tarifa) or nueva_tarifa <= 0:
        raise ValueError("La tarifa debe ser mayor a cero.")

    dueno = conn.execute("SELECT id FROM Duenos WHERE id = ?", (dueno_id,)).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    usuario = conn.execute(
        """
        SELECT id FROM Usuarios
        WHERE dueno_id = ? AND rol = 'DUENO' AND activo = 1
        ORDER BY id
        LIMIT 1
        """,
        (dueno_id,),
    ).fetchone()
    if usuario is None:
        raise ValueError("No se encontró un usuario dueño para esta flota.")

    vigente_desde = datetime.now().strftime("%Y-%m-%d")
    conn.execute(
        """
        INSERT INTO HistorialCuotas
            (dueno_id, monto, vigente_desde, modificado_por)
        VALUES (?, ?, ?, ?)
        """,
        (dueno_id, nueva_tarifa, vigente_desde, usuario["id"]),
    )
    conn.commit()
    return {"dueno_id": dueno_id, "monto": nueva_tarifa, "vigente_desde": vigente_desde}


def cambiar_hora_tope(conn, dueno_id, nueva_hora):
    """Actualiza la hora tope de la flota indicada."""
    try:
        dueno_id = int(dueno_id)
    except (TypeError, ValueError):
        raise ValueError("El dueño indicado no es válido.")

    if not isinstance(nueva_hora, str):
        raise ValueError("La hora tope debe tener formato HH:MM.")
    try:
        hora = datetime.strptime(nueva_hora, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("La hora tope debe tener formato HH:MM.")

    dueno = conn.execute("SELECT id FROM Duenos WHERE id = ?", (dueno_id,)).fetchone()
    if dueno is None:
        raise ValueError("Dueño no encontrado.")

    existente = conn.execute(
        "SELECT dueno_id FROM Configuracion WHERE dueno_id = ?",
        (dueno_id,),
    ).fetchone()
    if existente is None:
        conn.execute(
            """
            INSERT INTO Configuracion (dueno_id, hora_tope, zona_horaria)
            VALUES (?, ?, 'America/Panama')
            """,
            (dueno_id, hora),
        )
    else:
        conn.execute(
            "UPDATE Configuracion SET hora_tope = ? WHERE dueno_id = ?",
            (hora, dueno_id),
        )
    conn.commit()
    return {"dueno_id": dueno_id, "hora_tope": hora}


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
        "SELECT dueno_id, rol FROM Usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise ValueError("Usuario no encontrado.")

    if (
        usuario["rol"] != "SUPER_ADMIN"
        and usuario["dueno_id"] != solicitud["taxista_dueno_id"]
    ):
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


def _primera_fecha_pendiente(conn, taxista_id, hasta):
    """Devuelve la fecha (AAAA-MM-DD) de la cuota pendiente más antigua, o None."""
    taxista = conn.execute(
        "SELECT dueno_id, fecha_ingreso FROM Taxistas WHERE id = ?", (taxista_id,)
    ).fetchone()
    inicio = _parse_fecha(taxista["fecha_ingreso"])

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
        (taxista_id, inicio.isoformat(), hasta.isoformat()),
    ).fetchall()
    pagos_por_dia = {fila["fecha_cuota"]: fila["total"] for fila in pagos}
    exonerados = _dias_exonerados(conn, taxista_id, inicio, hasta)

    dia = inicio
    while dia <= hasta:
        if dia.weekday() <= 5 and dia.isoformat() not in exonerados:
            pagado = pagos_por_dia.get(dia.isoformat(), 0.0)
            if _cuota_vigente(cuotas, dia) - pagado > EPSILON:
                return dia.isoformat()
        dia += timedelta(days=1)
    return None


def solicitar_abono(conn, cobrador_id, taxista_id, monto):
    """Crea una solicitud de abono parcial pendiente de aprobación del dueño."""
    try:
        monto = float(monto)
    except (TypeError, ValueError):
        raise ValueError("El monto del abono debe ser un número válido.")
    if not math.isfinite(monto) or monto <= 0:
        raise ValueError("El monto del abono debe ser mayor a cero.")

    cobrador = conn.execute(
        "SELECT dueno_id FROM Usuarios WHERE id = ?", (cobrador_id,)
    ).fetchone()
    if cobrador is None:
        raise ValueError("Usuario no encontrado.")

    taxista = conn.execute(
        "SELECT dueno_id FROM Taxistas WHERE id = ?", (taxista_id,)
    ).fetchone()
    if taxista is None:
        raise ValueError("Taxista no encontrado.")

    if cobrador["dueno_id"] != taxista["dueno_id"]:
        raise ValueError(
            "Permiso denegado: el taxista no pertenece a la flota del cobrador."
        )

    cursor = conn.execute(
        """
        INSERT INTO SolicitudesAbono
            (taxista_id, cobrador_id, monto, fecha_solicitud, estado)
        VALUES (?, ?, ?, ?, 'PENDIENTE')
        """,
        (taxista_id, cobrador_id, monto, datetime.now().date().isoformat()),
    )
    conn.commit()
    marcar_cambio(conn)
    return cursor.lastrowid


def _obtener_abono_pendiente(conn, dueno_id, solicitud_id):
    """Devuelve la solicitud PENDIENTE si el usuario dueño es de la flota del taxista."""
    solicitud = conn.execute(
        """
        SELECT s.id, s.taxista_id, s.cobrador_id, s.monto, s.estado,
               t.dueno_id AS taxista_dueno_id
        FROM SolicitudesAbono s
        JOIN Taxistas t ON t.id = s.taxista_id
        WHERE s.id = ?
        """,
        (solicitud_id,),
    ).fetchone()
    if solicitud is None:
        raise ValueError("Solicitud de abono no encontrada.")
    if solicitud["estado"] != "PENDIENTE":
        raise ValueError("La solicitud de abono ya fue resuelta.")

    dueno = conn.execute(
        "SELECT dueno_id, rol FROM Usuarios WHERE id = ? AND activo = 1",
        (dueno_id,),
    ).fetchone()
    if (
        dueno is None
        or dueno["rol"] != "DUENO"
        or dueno["dueno_id"] != solicitud["taxista_dueno_id"]
    ):
        raise ValueError("Permiso denegado: la solicitud no pertenece a su flota.")
    return solicitud


def obtener_abonos_pendientes(conn, dueno_id):
    """Lista las solicitudes de abono PENDIENTES de la flota del usuario dueño."""
    dueno = conn.execute(
        "SELECT dueno_id, rol FROM Usuarios WHERE id = ? AND activo = 1",
        (dueno_id,),
    ).fetchone()
    if dueno is None or dueno["rol"] != "DUENO" or dueno["dueno_id"] is None:
        raise ValueError("Permiso denegado: se requiere un usuario dueño activo.")

    filas = conn.execute(
        """
        SELECT s.id, s.taxista_id, s.monto, s.fecha_solicitud,
               t.nombre AS taxista_nombre, t.placa AS taxista_placa,
               u.nombre_usuario AS cobrador_nombre
        FROM SolicitudesAbono s
        JOIN Taxistas t ON t.id = s.taxista_id
        JOIN Usuarios u ON u.id = s.cobrador_id
        WHERE s.estado = 'PENDIENTE' AND t.dueno_id = ?
        ORDER BY s.id
        """,
        (dueno["dueno_id"],),
    ).fetchall()
    return [dict(fila) for fila in filas]


def aprobar_abono(conn, dueno_id, solicitud_id):
    """Aprueba un abono y lo registra como pago del taxista.

    `dueno_id` es el id del usuario con rol DUENO (Usuarios.id), que se guarda
    en `aprobado_por`.
    """
    solicitud = _obtener_abono_pendiente(conn, dueno_id, solicitud_id)

    fecha_cuota = _primera_fecha_pendiente(
        conn, solicitud["taxista_id"], datetime.now().date()
    )
    if fecha_cuota is None:
        raise ValueError("El taxista no tiene cuotas pendientes.")

    try:
        # El UPDATE y los pagos se confirman juntos en el commit de registrar_pago.
        cursor = conn.execute(
            """
            UPDATE SolicitudesAbono
            SET estado = 'APROBADA',
                aprobado_por = ?,
                fecha_aprobacion = ?
            WHERE id = ? AND estado = 'PENDIENTE'
            """,
            (dueno_id, datetime.now().date().isoformat(), solicitud_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("La solicitud de abono ya fue resuelta.")
        registrar_pago(
            conn,
            solicitud["cobrador_id"],
            solicitud["taxista_id"],
            fecha_cuota,
            solicitud["monto"],
        )
        marcar_cambio(conn)
    except Exception:
        conn.rollback()
        raise
    return True


def rechazar_abono(conn, dueno_id, solicitud_id):
    """Rechaza una solicitud de abono pendiente sin registrar ningún pago."""
    _obtener_abono_pendiente(conn, dueno_id, solicitud_id)

    cursor = conn.execute(
        """
        UPDATE SolicitudesAbono
        SET estado = 'RECHAZADA',
            aprobado_por = ?,
            fecha_aprobacion = ?
        WHERE id = ? AND estado = 'PENDIENTE'
        """,
        (dueno_id, datetime.now().date().isoformat(), solicitud_id),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        raise ValueError("La solicitud de abono ya fue resuelta.")
    conn.commit()
    marcar_cambio(conn)
    return True


def solicitar_exoneracion(conn, taxista_id, fecha, motivo):
    """Registra una exoneración pendiente de aprobación del dueño y devuelve su ID."""
    fecha_texto = _parse_fecha(fecha).isoformat()

    motivo = str(motivo or "").strip()
    if not motivo:
        raise ValueError("El motivo de la exoneración es obligatorio.")

    taxista = conn.execute(
        "SELECT id FROM Taxistas WHERE id = ?", (taxista_id,)
    ).fetchone()
    if taxista is None:
        raise ValueError("Taxista no encontrado.")

    try:
        cursor = conn.execute(
            "INSERT INTO Exoneraciones (taxista_id, fecha, motivo) VALUES (?, ?, ?)",
            (taxista_id, fecha_texto, motivo),
        )
        conn.commit()
        marcar_cambio(conn)
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if "UNIQUE" in str(exc).upper():
            raise ValueError(
                "Ya existe una exoneración para ese taxista y fecha."
            ) from exc
        raise
    return cursor.lastrowid


def exonerar_dia(conn, dueno_id, taxista_id, fecha, motivo):
    """Registra una exoneración aprobada directamente por el usuario dueño."""
    fecha_texto = _parse_fecha(fecha).isoformat()

    motivo = str(motivo or "").strip()
    if not motivo:
        raise ValueError("El motivo de la exoneración es obligatorio.")

    dueno = conn.execute(
        "SELECT dueno_id, rol FROM Usuarios WHERE id = ? AND activo = 1",
        (dueno_id,),
    ).fetchone()
    if dueno is None or dueno["rol"] != "DUENO" or dueno["dueno_id"] is None:
        raise ValueError("Permiso denegado: se requiere un usuario dueño activo.")

    taxista = conn.execute(
        "SELECT dueno_id FROM Taxistas WHERE id = ? AND activo = 1",
        (taxista_id,),
    ).fetchone()
    if taxista is None or taxista["dueno_id"] != dueno["dueno_id"]:
        raise ValueError("Permiso denegado: el taxista no pertenece a su flota.")

    fecha_aprobacion = datetime.now().date().isoformat()
    try:
        cursor = conn.execute(
            """
            INSERT INTO Exoneraciones
                (taxista_id, fecha, motivo, aprobado_por, fecha_aprobacion)
            VALUES (?, ?, ?, ?, ?)
            """,
            (taxista_id, fecha_texto, motivo, dueno_id, fecha_aprobacion),
        )
        conn.commit()
        marcar_cambio(conn)
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if "UNIQUE" in str(exc).upper():
            raise ValueError(
                "Ya existe una exoneración para ese taxista y fecha."
            ) from exc
        raise
    return cursor.lastrowid


def _obtener_exoneracion_pendiente(conn, dueno_id, exoneracion_id):
    """Devuelve la exoneración pendiente si pertenece a la flota del dueño."""
    exoneracion = conn.execute(
        """
        SELECT e.id, e.aprobado_por, t.dueno_id AS taxista_dueno_id
        FROM Exoneraciones e
        JOIN Taxistas t ON t.id = e.taxista_id
        WHERE e.id = ?
        """,
        (exoneracion_id,),
    ).fetchone()
    if exoneracion is None:
        raise ValueError("Exoneración no encontrada.")
    if exoneracion["aprobado_por"] is not None:
        raise ValueError("La exoneración ya fue resuelta.")

    dueno = conn.execute(
        "SELECT dueno_id, rol FROM Usuarios WHERE id = ? AND activo = 1",
        (dueno_id,),
    ).fetchone()
    if (
        dueno is None
        or dueno["rol"] != "DUENO"
        or dueno["dueno_id"] != exoneracion["taxista_dueno_id"]
    ):
        raise ValueError("Permiso denegado: la exoneración no pertenece a su flota.")
    return exoneracion


def obtener_exoneraciones_pendientes(conn, dueno_id):
    """Lista las exoneraciones pendientes de la flota del usuario dueño."""
    dueno = conn.execute(
        "SELECT dueno_id, rol FROM Usuarios WHERE id = ? AND activo = 1",
        (dueno_id,),
    ).fetchone()
    if dueno is None or dueno["rol"] != "DUENO" or dueno["dueno_id"] is None:
        raise ValueError("Permiso denegado: se requiere un usuario dueño activo.")

    filas = conn.execute(
        """
        SELECT e.id, e.taxista_id, e.fecha, e.motivo,
               t.nombre AS taxista_nombre, t.placa AS taxista_placa
        FROM Exoneraciones e
        JOIN Taxistas t ON t.id = e.taxista_id
        WHERE e.aprobado_por IS NULL AND t.dueno_id = ?
        ORDER BY e.fecha, e.id
        """,
        (dueno["dueno_id"],),
    ).fetchall()
    return [dict(fila) for fila in filas]


def aprobar_exoneracion(conn, dueno_id, exoneracion_id):
    """Aprueba una exoneración pendiente. `dueno_id` es el Usuarios.id del dueño."""
    _obtener_exoneracion_pendiente(conn, dueno_id, exoneracion_id)

    cursor = conn.execute(
        """
        UPDATE Exoneraciones
        SET aprobado_por = ?, fecha_aprobacion = ?
        WHERE id = ? AND aprobado_por IS NULL
        """,
        (dueno_id, datetime.now().date().isoformat(), exoneracion_id),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        raise ValueError("La exoneración ya fue resuelta.")
    conn.commit()
    marcar_cambio(conn)
    return True


def rechazar_exoneracion(conn, dueno_id, exoneracion_id):
    """Rechaza una exoneración pendiente y la elimina de la lista de solicitudes."""
    _obtener_exoneracion_pendiente(conn, dueno_id, exoneracion_id)

    cursor = conn.execute(
        "DELETE FROM Exoneraciones WHERE id = ? AND aprobado_por IS NULL",
        (exoneracion_id,),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        raise ValueError("La exoneración ya fue resuelta.")
    conn.commit()
    marcar_cambio(conn)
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
        SELECT id, nombre, telefono_whatsapp, fecha_ingreso, cedula, numero_licencia,
               tipo_licencia, vencimiento_licencia, placa, cupo, marca_modelo, anio,
               direccion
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
        estados_exoneracion = _estados_exoneracion(
            conn, taxista["id"], lunes, lunes + timedelta(days=6)
        )

        ingreso = datetime.strptime(taxista["fecha_ingreso"], "%Y-%m-%d").date()
        dias = {}
        for i, nombre_dia in enumerate(nombres_dias):
            dia = lunes + timedelta(days=i)
            clave = dia.isoformat()

            if clave in estados_exoneracion:
                dias[nombre_dia] = estados_exoneracion[clave]
            elif dia > hoy:
                dias[nombre_dia] = "futuro"
            elif dia < ingreso:
                dias[nombre_dia] = "gris"
            elif clave in dias_libres:
                dias[nombre_dia] = "libre"
            elif dia.weekday() == 6:
                en_paz_y_salvo = esta_paz_y_salvo(
                    conn, taxista["id"], lunes.isoformat()
                )
                dias[nombre_dia] = "verde" if en_paz_y_salvo else "rojo"
            else:
                cuota = _cuota_vigente(cuotas, dia)
                pagado = pagos_por_dia.get(clave, 0.0)
                if cuota <= 0:
                    dias[nombre_dia] = "gris"
                elif pagado > 0 and pagado >= cuota - EPSILON:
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
                "cedula": taxista["cedula"],
                "numero_licencia": taxista["numero_licencia"],
                "tipo_licencia": taxista["tipo_licencia"],
                "vencimiento_licencia": taxista["vencimiento_licencia"],
                "placa": taxista["placa"],
                "cupo": taxista["cupo"],
                "marca_modelo": taxista["marca_modelo"],
                "anio": taxista["anio"],
                "direccion": taxista["direccion"],
                "fecha_ingreso": taxista["fecha_ingreso"],
                "deuda": calcular_deuda(conn, taxista["id"], fecha_actual),
                "dias": dias,
            }
        )

    return panel
