from db import get_connection


def registrar_pago(conn, usuario_id, taxista_id, fecha_cuota, monto):
    """Registra un pago de cuota, validando que el taxista pertenezca a la flota del usuario."""
    pass


def calcular_deuda(conn, taxista_id, fecha_actual):
    """Calcula la deuda pendiente del taxista a la fecha indicada."""
    pass


def esta_paz_y_salvo(conn, taxista_id, fecha_lunes):
    """Indica si el taxista tiene pagadas todas sus cuotas de lunes a sábado en la semana dada."""
    pass


def solicitar_domingo(conn, taxista_id, fecha_domingo):
    """Crea una solicitud de domingo libre, verificando que la fecha sea domingo y no esté duplicada."""
    pass


def aprobar_domingo(conn, usuario_id, solicitud_id):
    """Aprueba una solicitud de domingo si el taxista está en paz y salvo."""
    pass


def obtener_panel_calendario(conn, dueno_id, fecha_actual):
    """Devuelve el estado del calendario de la flota del dueño a la fecha indicada."""
    pass
