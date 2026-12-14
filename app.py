import datetime
import json
import math
import os
import re
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer

from db import get_connection, inicializar_db
from flota import (
    aprobar_abono,
    aprobar_exoneracion,
    bloquear_taxista,
    cambiar_estado_dueno,
    cambiar_hora_tope,
    cambiar_tarifa,
    configurar_flota_inicial,
    crear_invitacion_registro,
    desbloquear_taxista,
    eliminar_flota,
    eliminar_taxista_permanente,
    exonerar_dia,
    generar_invitacion_recuperacion,
    guardar_telefono_soporte,
    obtener_exoneraciones_pendientes,
    obtener_taxistas_bloqueados,
    obtener_invitacion,
    obtener_lista_duenos,
    obtener_abonos_pendientes,
    obtener_panel_calendario,
    obtener_telefono_soporte,
    registrar_desde_invitacion,
    registrar_pago,
    registrar_taxista,
    rechazar_abono,
    rechazar_exoneracion,
    solicitar_abono,
    solicitar_exoneracion,
)
from seguridad import (
    generar_token,
    hash_token,
    verificar_contrasena,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INDEX_PATH = os.path.join(BASE_DIR, "static", "index.html")
STATIC_DIR = os.path.join(BASE_DIR, "static")
TIPOS_ESTATICOS = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}
DURACION_SESION_HORAS = 12
RUTA_RESOLVER_ABONO = re.compile(r"^/api/abonos/(\d+)/(aprobar|rechazar)$")
RUTA_RESOLVER_EXONERACION = re.compile(
    r"^/api/exoneraciones/(\d+)/(aprobar|rechazar)$"
)
RUTA_ESTADO_TAXISTA = re.compile(r"^/api/taxistas/(\d+)/(bloquear|desbloquear)$")
RUTA_ELIMINAR_TAXISTA = re.compile(r"^/api/taxistas/(\d+)$")
RUTA_ELIMINAR_FLOTA = re.compile(r"^/api/flota/(\d+)$")


class Manejador(BaseHTTPRequestHandler):
    def _enviar(self, codigo, cuerpo, content_type):
        self.send_response(codigo)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        if cuerpo:
            self.wfile.write(cuerpo)

    def _enviar_json(self, codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self._enviar(codigo, cuerpo, "application/json; charset=utf-8")

    def _leer_json(self):
        longitud = int(self.headers.get("Content-Length", 0) or 0)
        try:
            cuerpo = self.rfile.read(longitud) if longitud else b"{}"
            datos = json.loads(cuerpo.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._enviar_json(400, {"ok": False, "error": "JSON invalido."})
            return None
        if not isinstance(datos, dict):
            self._enviar_json(400, {"ok": False, "error": "JSON invalido."})
            return None
        return datos

    def do_OPTIONS(self):
        self._enviar(204, b"", "text/plain; charset=utf-8")

    def do_GET(self):
        ruta = urllib.parse.urlparse(self.path)

        if ruta.path == "/":
            self._servir_index()
        elif ruta.path.startswith("/static/"):
            self._servir_estatico(ruta.path[len("/static/"):])
        elif ruta.path == "/api/panel":
            self._servir_panel(ruta.query)
        elif ruta.path == "/api/duenos":
            self._servir_duenos()
        elif ruta.path == "/api/taxistas/bloqueados":
            self._servir_taxistas_bloqueados()
        elif ruta.path == "/api/invitacion":
            self._servir_invitacion(ruta.query)
        elif ruta.path == "/api/configuracion":
            self._servir_configuracion()
        elif ruta.path == "/api/abonos/pendientes":
            self._servir_abonos_pendientes()
        elif ruta.path == "/api/exoneraciones/pendientes":
            self._servir_exoneraciones_pendientes()
        elif ruta.path == "/api/sesion":
            self._servir_sesion()
        elif ruta.path == "/api/eventos":
            self._servir_eventos()
        else:
            self._enviar_json(404, {"error": "Ruta no encontrada"})

    def do_POST(self):
        ruta = urllib.parse.urlparse(self.path)
        if ruta.path == "/api/taxistas":
            self._crear_taxista()
        elif RUTA_ESTADO_TAXISTA.match(ruta.path):
            taxista_id, accion = RUTA_ESTADO_TAXISTA.match(ruta.path).groups()
            self._cambiar_estado_taxista(int(taxista_id), accion)
        elif ruta.path == "/api/pagos":
            self._registrar_pago()
        elif ruta.path == "/api/login":
            self._login()
        elif ruta.path == "/api/logout":
            self._logout()
        elif ruta.path == "/api/registro":
            self._registro()
        elif ruta.path == "/api/duenos/invitacion":
            self._crear_invitacion()
        elif ruta.path == "/api/duenos/recuperacion":
            self._generar_recuperacion()
        elif ruta.path == "/api/duenos/estado":
            self._cambiar_estado_dueno()
        elif ruta.path == "/api/configuracion":
            self._guardar_configuracion()
        elif ruta.path == "/api/configuracion/tarifa":
            self._cambiar_tarifa()
        elif ruta.path == "/api/configuracion/hora-tope":
            self._cambiar_hora_tope()
        elif ruta.path == "/api/configuracion/inicial":
            self._configurar_flota_inicial()
        elif ruta.path == "/api/abonos":
            self._solicitar_abono()
        elif RUTA_RESOLVER_ABONO.match(ruta.path):
            solicitud_id, accion = RUTA_RESOLVER_ABONO.match(ruta.path).groups()
            self._resolver_abono(int(solicitud_id), accion)
        elif ruta.path == "/api/exoneraciones":
            self._solicitar_exoneracion()
        elif RUTA_RESOLVER_EXONERACION.match(ruta.path):
            exoneracion_id, accion = RUTA_RESOLVER_EXONERACION.match(
                ruta.path
            ).groups()
            self._resolver_exoneracion(int(exoneracion_id), accion)
        else:
            self._enviar_json(404, {"error": "Ruta no encontrada"})

    def do_DELETE(self):
        ruta = urllib.parse.urlparse(self.path)
        if RUTA_ELIMINAR_TAXISTA.match(ruta.path):
            taxista_id = RUTA_ELIMINAR_TAXISTA.match(ruta.path).group(1)
            self._eliminar_taxista_permanente(int(taxista_id))
        elif RUTA_ELIMINAR_FLOTA.match(ruta.path):
            dueno_id = RUTA_ELIMINAR_FLOTA.match(ruta.path).group(1)
            self._eliminar_flota(int(dueno_id))
        else:
            self._enviar_json(404, {"error": "Ruta no encontrada"})

    def _servir_index(self):
        try:
            with open(INDEX_PATH, "rb") as archivo:
                contenido = archivo.read()
        except OSError:
            self._enviar(
                500,
                b"Error al cargar la pagina principal.",
                "text/plain; charset=utf-8",
            )
            return

        self._enviar(200, contenido, "text/html; charset=utf-8")

    def _servir_estatico(self, nombre):
        nombre = urllib.parse.unquote(nombre)
        extension = os.path.splitext(nombre)[1].lower()
        # Solo imágenes ubicadas directamente en static/ (sin subcarpetas ni "..").
        if (
            not nombre
            or nombre != os.path.basename(nombre)
            or extension not in TIPOS_ESTATICOS
        ):
            self._enviar_json(404, {"error": "Ruta no encontrada"})
            return
        try:
            with open(os.path.join(STATIC_DIR, nombre), "rb") as archivo:
                contenido = archivo.read()
        except OSError:
            self._enviar_json(404, {"error": "Ruta no encontrada"})
            return
        self._enviar(200, contenido, TIPOS_ESTATICOS[extension])

    def _token_de_peticion(self):
        encabezado = self.headers.get("Authorization", "")
        if not encabezado.startswith("Bearer "):
            return None
        return encabezado[7:].strip() or None

    def _crear_sesion(self, conn, usuario_id):
        token = generar_token()
        expira = (
            datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(hours=DURACION_SESION_HORAS)
        ).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO Sesiones (token_hash, usuario_id, fecha_expiracion)
            VALUES (?, ?, ?)
            """,
            (hash_token(token), usuario_id, expira),
        )
        conn.commit()
        return token

    def _requerir_sesion(self, roles=None):
        token = self._token_de_peticion()
        if not token:
            self._enviar_json(401, {"ok": False, "error": "Sesión requerida."})
            return None

        conn = get_connection()
        try:
            fila = conn.execute(
                """
                SELECT
                    s.usuario_id AS id,
                    u.nombre_usuario,
                    COALESCE(NULLIF(TRIM(u.nombre), ''), u.nombre_usuario) AS nombre_real,
                    u.rol,
                    u.dueno_id,
                    u.activo AS usuario_activo,
                    d.activo AS dueno_activo,
                    d.nombre AS dueno_nombre
                FROM Sesiones s
                JOIN Usuarios u ON u.id = s.usuario_id
                LEFT JOIN Duenos d ON d.id = u.dueno_id
                WHERE s.token_hash = ?
                  AND datetime(s.fecha_expiracion) > datetime('now')
                """,
                (hash_token(token),),
            ).fetchone()
        finally:
            conn.close()

        if fila is None:
            self._enviar_json(
                401, {"ok": False, "error": "Sesión inválida o expirada."}
            )
            return None
        if not fila["usuario_activo"]:
            self._enviar_json(403, {"ok": False, "error": "Usuario bloqueado."})
            return None
        if (
            fila["rol"] != "SUPER_ADMIN"
            and (fila["dueno_id"] is None or not fila["dueno_activo"])
        ):
            self._enviar_json(
                403,
                {
                    "ok": False,
                    "error": "Acceso bloqueado por el administrador.",
                },
            )
            return None
        if roles is not None and fila["rol"] not in roles:
            self._enviar_json(403, {"ok": False, "error": "Permiso denegado."})
            return None

        return dict(fila)

    def _servir_sesion(self):
        usuario = self._requerir_sesion()
        if usuario is None:
            return
        self._enviar_json(
            200,
            {
                "ok": True,
                "id": usuario["id"],
                "nombre_usuario": usuario["nombre_usuario"],
                "nombre_real": usuario["nombre_real"],
                "nombre": usuario["nombre_real"],
                "rol": usuario["rol"],
                "dueno_id": usuario["dueno_id"],
                "dueno_nombre": usuario["dueno_nombre"],
            },
        )

    def _servir_panel(self, query):
        usuario = self._requerir_sesion()
        if usuario is None:
            return

        parametros = urllib.parse.parse_qs(query)
        dueno_id = parametros.get("dueno_id", [None])[0]

        conn = get_connection()
        try:
            if usuario["rol"] == "SUPER_ADMIN":
                if dueno_id is None:
                    fila = conn.execute(
                        "SELECT id FROM Duenos WHERE activo = 1 ORDER BY id LIMIT 1"
                    ).fetchone()
                    if fila is None:
                        self._enviar_json(200, [])
                        return
                    dueno_id = fila["id"]
                else:
                    dueno_id = int(dueno_id)
            else:
                if usuario["dueno_id"] is None:
                    self._enviar_json(
                        403, {"ok": False, "error": "El usuario no tiene flota."}
                    )
                    return
                dueno_id = usuario["dueno_id"]

            fecha_actual = datetime.date.today().isoformat()
            hora_actual = datetime.datetime.now().strftime("%H:%M")
            panel = obtener_panel_calendario(
                conn, dueno_id, fecha_actual, hora_actual
            )
            self._enviar_json(200, panel)
        except (TypeError, ValueError):
            self._enviar_json(400, {"error": "Parametro dueno_id invalido."})
        except Exception as exc:
            self._enviar_json(500, {"error": str(exc)})
        finally:
            conn.close()

    def _servir_duenos(self):
        usuario = self._requerir_sesion(("SUPER_ADMIN",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            self._enviar_json(200, obtener_lista_duenos(conn))
        except Exception as exc:
            self._enviar_json(500, {"error": str(exc)})
        finally:
            conn.close()

    def _servir_invitacion(self, query):
        parametros = urllib.parse.parse_qs(query)
        token = parametros.get("token", [None])[0]
        conn = get_connection()
        try:
            invitacion = obtener_invitacion(conn, token)
            if invitacion is None:
                self._enviar_json(
                    404,
                    {"ok": False, "error": "El enlace no es válido o ya expiró."},
                )
                return
            self._enviar_json(200, {"ok": True, **invitacion})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _servir_configuracion(self):
        usuario = self._requerir_sesion()
        if usuario is None:
            return
        conn = get_connection()
        try:
            datos = {
                "ok": True,
                "telefono_soporte": obtener_telefono_soporte(conn),
            }
            if usuario["rol"] in ("DUENO", "COBRADOR") and usuario["dueno_id"] is not None:
                tarifa = conn.execute(
                    """
                    SELECT monto FROM HistorialCuotas
                    WHERE dueno_id = ?
                    ORDER BY vigente_desde DESC, id DESC
                    LIMIT 1
                    """,
                    (usuario["dueno_id"],),
                ).fetchone()
                configuracion = conn.execute(
                    "SELECT hora_tope FROM Configuracion WHERE dueno_id = ?",
                    (usuario["dueno_id"],),
                ).fetchone()
                datos["tarifa"] = tarifa["monto"] if tarifa else None
                datos["hora_tope"] = (
                    configuracion["hora_tope"] if configuracion else "18:00"
                )
            self._enviar_json(200, datos)
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _crear_taxista(self):
        usuario = self._requerir_sesion(("SUPER_ADMIN", "DUENO"))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            paga_dia_actual = datos.get("paga_dia_actual")
            if not isinstance(paga_dia_actual, bool):
                paga_dia_actual = None
            registrar_taxista(
                conn,
                usuario["id"],
                datos.get("nombre"),
                datos.get("placa"),
                datos.get("telefono_whatsapp"),
                datos.get("dueno_id"),
                cedula=datos.get("cedula"),
                numero_licencia=datos.get("numero_licencia"),
                tipo_licencia=datos.get("tipo_licencia"),
                vencimiento_licencia=datos.get("vencimiento_licencia"),
                marca_modelo=datos.get("marca_modelo"),
                anio=datos.get("anio"),
                cupo=datos.get("cupo"),
                direccion=datos.get("direccion"),
                paga_dia_actual=paga_dia_actual,
            )
            self._enviar_json(
                201, {"ok": True, "mensaje": "Taxista registrado correctamente."}
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _servir_taxistas_bloqueados(self):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            taxistas = obtener_taxistas_bloqueados(conn, usuario["dueno_id"])
            self._enviar_json(200, {"ok": True, "taxistas": taxistas})
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _cambiar_estado_taxista(self, taxista_id, accion):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            if accion == "bloquear":
                bloquear_taxista(conn, usuario["dueno_id"], taxista_id)
                mensaje = "Taxista bloqueado correctamente."
            else:
                desbloquear_taxista(conn, usuario["dueno_id"], taxista_id)
                mensaje = "Taxista desbloqueado correctamente."
            self._enviar_json(200, {"ok": True, "mensaje": mensaje})
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _eliminar_taxista_permanente(self, taxista_id):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            eliminar_taxista_permanente(conn, usuario["dueno_id"], taxista_id)
            self._enviar_json(
                200, {"ok": True, "mensaje": "Taxista eliminado permanentemente."}
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _eliminar_flota(self, dueno_id):
        usuario = self._requerir_sesion(("SUPER_ADMIN",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            eliminar_flota(conn, dueno_id)
            self._enviar_json(
                200, {"ok": True, "mensaje": "Flota eliminada correctamente."}
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _servir_abonos_pendientes(self):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            abonos = obtener_abonos_pendientes(conn, usuario["id"])
            self._enviar_json(200, {"ok": True, "abonos": abonos})
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _solicitar_abono(self):
        usuario = self._requerir_sesion(("COBRADOR",))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        try:
            taxista_id = int(datos["taxista_id"])
            monto = float(datos["monto"])
            if not math.isfinite(monto):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            self._enviar_json(
                400,
                {
                    "ok": False,
                    "error": "Datos invalidos. Se requiere taxista_id y monto numerico.",
                },
            )
            return

        conn = get_connection()
        try:
            solicitud_id = solicitar_abono(conn, usuario["id"], taxista_id, monto)
            self._enviar_json(
                201,
                {
                    "ok": True,
                    "id": solicitud_id,
                    "mensaje": "Solicitud de abono enviada al dueño.",
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _resolver_abono(self, solicitud_id, accion):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            if accion == "aprobar":
                aprobar_abono(conn, usuario["id"], solicitud_id)
                estado, mensaje = "APROBADA", "Abono aprobado y registrado como pago."
            else:
                rechazar_abono(conn, usuario["id"], solicitud_id)
                estado, mensaje = "RECHAZADA", "Abono rechazado."
            self._enviar_json(
                200,
                {"ok": True, "id": solicitud_id, "estado": estado, "mensaje": mensaje},
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _servir_exoneraciones_pendientes(self):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            exoneraciones = obtener_exoneraciones_pendientes(conn, usuario["id"])
            self._enviar_json(200, {"ok": True, "exoneraciones": exoneraciones})
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _solicitar_exoneracion(self):
        usuario = self._requerir_sesion(("DUENO", "COBRADOR"))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        try:
            taxista_id = int(datos["taxista_id"])
        except (KeyError, TypeError, ValueError):
            self._enviar_json(
                400, {"ok": False, "error": "Se requiere un taxista_id numerico."}
            )
            return

        conn = get_connection()
        try:
            taxista = conn.execute(
                "SELECT dueno_id FROM Taxistas WHERE id = ? AND activo = 1",
                (taxista_id,),
            ).fetchone()
            if taxista is None:
                self._enviar_json(
                    404, {"ok": False, "error": "Taxista no encontrado."}
                )
                return
            if taxista["dueno_id"] != usuario["dueno_id"]:
                self._enviar_json(
                    403,
                    {
                        "ok": False,
                        "error": "No puede justificar días de otra flota.",
                    },
                )
                return

            if usuario["rol"] == "DUENO":
                exoneracion_id = exonerar_dia(
                    conn,
                    usuario["id"],
                    taxista_id,
                    datos.get("fecha"),
                    datos.get("motivo"),
                )
                estado = "APROBADA"
                mensaje = "Día exonerado correctamente."
            else:
                exoneracion_id = solicitar_exoneracion(
                    conn, taxista_id, datos.get("fecha"), datos.get("motivo")
                )
                estado = "PENDIENTE"
                mensaje = "Solicitud de exoneración enviada al dueño."
            self._enviar_json(
                201,
                {
                    "ok": True,
                    "id": exoneracion_id,
                    "estado": estado,
                    "mensaje": mensaje,
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _resolver_exoneracion(self, exoneracion_id, accion):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        conn = get_connection()
        try:
            if accion == "aprobar":
                aprobar_exoneracion(conn, usuario["id"], exoneracion_id)
                estado, mensaje = (
                    "APROBADA",
                    "Exoneración aprobada. El día ya no genera deuda.",
                )
            else:
                rechazar_exoneracion(conn, usuario["id"], exoneracion_id)
                estado, mensaje = "RECHAZADA", "Exoneración rechazada."
            self._enviar_json(
                200,
                {
                    "ok": True,
                    "id": exoneracion_id,
                    "estado": estado,
                    "mensaje": mensaje,
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _registrar_pago(self):
        usuario = self._requerir_sesion(("SUPER_ADMIN", "DUENO", "COBRADOR"))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        try:
            taxista_id = int(datos["taxista_id"])
        except (KeyError, TypeError, ValueError):
            self._enviar_json(
                400, {"ok": False, "error": "Se requiere un taxista_id numerico."}
            )
            return

        fecha_cuota = datos.get("fecha_cuota")
        try:
            if not isinstance(fecha_cuota, str):
                raise ValueError
            fecha_cuota = datetime.datetime.strptime(
                fecha_cuota, "%Y-%m-%d"
            ).date().isoformat()
        except ValueError:
            self._enviar_json(
                400,
                {"ok": False, "error": "La fecha_cuota debe tener formato AAAA-MM-DD."},
            )
            return

        try:
            monto = float(datos["monto"])
            if not math.isfinite(monto):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            self._enviar_json(
                400, {"ok": False, "error": "El monto debe ser un numero valido."}
            )
            return

        conn = get_connection()
        try:
            registrar_pago(
                conn,
                usuario["id"],
                taxista_id,
                fecha_cuota,
                monto,
                saldar_deuda=datos.get("saldar_deuda") is True,
                exigir_cuota_completa=usuario["rol"] == "COBRADOR",
            )
            self._enviar_json(
                201, {"ok": True, "mensaje": "Pago registrado correctamente."}
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _login(self):
        datos = self._leer_json()
        if datos is None:
            return

        usuario = datos.get("usuario")
        contrasena = datos.get("contrasena")
        if not usuario or not contrasena:
            self._enviar_json(
                400,
                {"ok": False, "error": "Usuario y contrasena son obligatorios."},
            )
            return

        conn = get_connection()
        try:
            fila = conn.execute(
                """
                SELECT
                    u.id,
                    u.nombre_usuario,
                    COALESCE(NULLIF(TRIM(u.nombre), ''), u.nombre_usuario) AS nombre_real,
                    u.rol,
                    u.dueno_id,
                    u.contrasena_hash,
                    u.activo,
                    d.activo AS dueno_activo,
                    d.nombre AS dueno_nombre
                FROM Usuarios u
                LEFT JOIN Duenos d ON d.id = u.dueno_id
                WHERE u.nombre_usuario = ?
                """,
                (usuario,),
            ).fetchone()
            if fila is None or not verificar_contrasena(
                contrasena, fila["contrasena_hash"]
            ):
                self._enviar_json(
                    401, {"ok": False, "error": "Credenciales invalidas."}
                )
                return

            if not fila["activo"]:
                self._enviar_json(
                    403, {"ok": False, "error": "Usuario bloqueado."}
                )
                return
            if (
                fila["rol"] != "SUPER_ADMIN"
                and (fila["dueno_id"] is None or not fila["dueno_activo"])
            ):
                self._enviar_json(
                    403,
                    {
                        "ok": False,
                        "error": "Acceso bloqueado por el administrador.",
                    },
                )
                return

            token = self._crear_sesion(conn, fila["id"])
            self._enviar_json(
                200,
                {
                    "ok": True,
                    "token": token,
                    "id": fila["id"],
                    "nombre_usuario": fila["nombre_usuario"],
                    "nombre_real": fila["nombre_real"],
                    "nombre": fila["nombre_real"],
                    "rol": fila["rol"],
                    "dueno_id": fila["dueno_id"],
                    "dueno_nombre": fila["dueno_nombre"],
                },
            )
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _logout(self):
        token = self._token_de_peticion()
        if token:
            conn = get_connection()
            try:
                conn.execute(
                    "DELETE FROM Sesiones WHERE token_hash = ?",
                    (hash_token(token),),
                )
                conn.commit()
            finally:
                conn.close()
        self._enviar_json(200, {"ok": True})

    def _registro(self):
        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            resultado = registrar_desde_invitacion(
                conn,
                datos.get("token"),
                datos.get("nombre_usuario"),
                datos.get("contrasena"),
                datos.get("telefono"),
                datos.get("nombre"),
            )
            self._enviar_json(
                201,
                {
                    "ok": True,
                    "mensaje": "Cuenta registrada correctamente.",
                    **resultado,
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _crear_invitacion(self):
        usuario = self._requerir_sesion(("SUPER_ADMIN",))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            resultado = crear_invitacion_registro(
                conn,
                usuario["id"],
                datos.get("nombre"),
                datos.get("telefono"),
                datos.get("dueno_id"),
            )
            self._enviar_json(201, {"ok": True, **resultado})
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _generar_recuperacion(self):
        usuario = self._requerir_sesion(("SUPER_ADMIN",))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            resultado = generar_invitacion_recuperacion(
                conn, usuario["id"], datos.get("dueno_id")
            )
            self._enviar_json(201, {"ok": True, **resultado})
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _cambiar_estado_dueno(self):
        usuario = self._requerir_sesion(("SUPER_ADMIN",))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            activo = cambiar_estado_dueno(
                conn,
                usuario["id"],
                datos.get("dueno_id"),
                bool(datos.get("activo")),
            )
            self._enviar_json(
                200,
                {
                    "ok": True,
                    "activo": activo,
                    "mensaje": (
                        "Acceso del dueño desbloqueado."
                        if activo
                        else "Acceso del dueño bloqueado."
                    ),
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _guardar_configuracion(self):
        usuario = self._requerir_sesion(("SUPER_ADMIN",))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            telefono = guardar_telefono_soporte(
                conn, usuario["id"], datos.get("telefono_soporte")
            )
            self._enviar_json(
                200,
                {
                    "ok": True,
                    "telefono_soporte": telefono,
                    "mensaje": "WhatsApp de soporte actualizado.",
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _cambiar_tarifa(self):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            nueva_tarifa = datos.get(
                "nueva_tarifa", datos.get("tarifa", datos.get("monto"))
            )
            resultado = cambiar_tarifa(
                conn, usuario["dueno_id"], nueva_tarifa
            )
            self._enviar_json(
                200,
                {
                    "ok": True,
                    "mensaje": "Tarifa diaria actualizada.",
                    **resultado,
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _cambiar_hora_tope(self):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            nueva_hora = datos.get("nueva_hora", datos.get("hora_tope"))
            resultado = cambiar_hora_tope(
                conn, usuario["dueno_id"], nueva_hora
            )
            self._enviar_json(
                200,
                {
                    "ok": True,
                    "mensaje": "Hora tope actualizada.",
                    **resultado,
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _configurar_flota_inicial(self):
        usuario = self._requerir_sesion(("DUENO",))
        if usuario is None:
            return

        datos = self._leer_json()
        if datos is None:
            return

        conn = get_connection()
        try:
            nombre_flota = datos.get("nombre_flota", datos.get("nombre"))
            tarifa = datos.get("tarifa")
            hora_tope = datos.get("hora_tope")
            whatsapp_soporte = datos.get(
                "whatsapp_soporte", datos.get("telefono_soporte")
            )
            resultado = configurar_flota_inicial(
                conn,
                usuario["dueno_id"],
                nombre_flota,
                tarifa,
                hora_tope,
                whatsapp_soporte,
            )
            self._enviar_json(
                200,
                {
                    "ok": True,
                    "mensaje": "Configuración inicial guardada.",
                    **resultado,
                },
            )
        except (TypeError, ValueError) as exc:
            self._enviar_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()

    def _servir_eventos(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

        ultima = None
        inicial = True
        try:
            while True:
                conn = get_connection()
                try:
                    fila = conn.execute(
                        "SELECT ultima_actualizacion FROM EstadoSistema WHERE id = 1"
                    ).fetchone()
                    actual = fila["ultima_actualizacion"] if fila else None
                finally:
                    conn.close()

                if inicial:
                    ultima = actual
                    inicial = False
                    mensaje = b": keep-alive\n\n"
                elif actual != ultima:
                    ultima = actual
                    mensaje = b"data: cambio\n\n"
                else:
                    mensaje = b": keep-alive\n\n"

                self.wfile.write(mensaje)
                self.wfile.flush()
                time.sleep(2)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
            return


class Servidor(ThreadingTCPServer):
    allow_reuse_address = True


def main():
    inicializar_db()
    puerto = int(os.environ.get("PORT", 8000))
    direccion = ("", puerto)
    with Servidor(direccion, Manejador) as servidor:
        print(f"Servidor iniciado en http://localhost:{puerto}")
        servidor.serve_forever()


if __name__ == "__main__":
    main()
