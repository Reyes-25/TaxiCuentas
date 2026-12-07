import datetime
import json
import math
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler

from socketserver import ThreadingTCPServer

from db import get_connection
from flota import obtener_panel_calendario, registrar_pago, registrar_taxista

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INDEX_PATH = os.path.join(BASE_DIR, "static", "index.html")


class Manejador(BaseHTTPRequestHandler):
    def _enviar(self, codigo, cuerpo, content_type):
        self.send_response(codigo)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        if cuerpo:
            self.wfile.write(cuerpo)

    def _enviar_json(self, codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self._enviar(codigo, cuerpo, "application/json; charset=utf-8")

    def do_OPTIONS(self):
        self._enviar(204, b"", "text/plain; charset=utf-8")

    def do_GET(self):
        ruta = urllib.parse.urlparse(self.path)

        if ruta.path == "/":
            self._servir_index()
        elif ruta.path == "/api/panel":
            self._servir_panel(ruta.query)
        else:
            self._enviar_json(404, {"error": "Ruta no encontrada"})

    def do_POST(self):
        ruta = urllib.parse.urlparse(self.path)
        if ruta.path == "/api/taxistas":
            self._crear_taxista()
        elif ruta.path == "/api/pagos":
            self._registrar_pago()
        elif ruta.path == "/api/login":
            self._login()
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

    def _servir_panel(self, query):
        parametros = urllib.parse.parse_qs(query)
        dueno_id = parametros.get("dueno_id", [None])[0]

        conn = get_connection()
        try:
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

    def _crear_taxista(self):
        longitud = int(self.headers.get("Content-Length", 0) or 0)
        try:
            cuerpo = self.rfile.read(longitud) if longitud else b"{}"
            datos = json.loads(cuerpo.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._enviar_json(400, {"error": "JSON invalido."})
            return

        conn = get_connection()
        try:
            usuario_id = int(datos.get("usuario_id", 1))
            registrar_taxista(
                conn,
                usuario_id,
                datos.get("nombre"),
                datos.get("placa"),
                datos.get("telefono_whatsapp"),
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

    def _registrar_pago(self):
        longitud = int(self.headers.get("Content-Length", 0) or 0)
        try:
            cuerpo = self.rfile.read(longitud) if longitud else b"{}"
            datos = json.loads(cuerpo.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._enviar_json(400, {"error": "JSON invalido."})
            return

        try:
            taxista_id = int(datos["taxista_id"])
            fecha_cuota = datos["fecha_cuota"]
            if not isinstance(fecha_cuota, str):
                raise ValueError
            fecha_cuota = datetime.datetime.strptime(
                fecha_cuota, "%Y-%m-%d"
            ).date().isoformat()
            monto = float(datos["monto"])
            if not math.isfinite(monto):
                raise ValueError
            usuario_id = int(datos.get("usuario_id", 1))
        except (KeyError, TypeError, ValueError):
            self._enviar_json(
                400,
                {
                    "ok": False,
                    "error": (
                        "Datos invalidos. Se requiere taxista_id, "
                        "fecha_cuota (AAAA-MM-DD) y monto numerico."
                    ),
                },
            )
            return

        conn = get_connection()
        try:
            registrar_pago(conn, usuario_id, taxista_id, fecha_cuota, monto)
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
        longitud = int(self.headers.get("Content-Length", 0) or 0)
        try:
            cuerpo = self.rfile.read(longitud) if longitud else b"{}"
            datos = json.loads(cuerpo.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._enviar_json(400, {"error": "JSON invalido."})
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
                SELECT id, rol, dueno_id
                FROM Usuarios
                WHERE nombre_usuario = ? AND contrasena_hash = ? AND activo = 1
                """,
                (usuario, contrasena),
            ).fetchone()
            if fila is None:
                self._enviar_json(
                    401, {"ok": False, "error": "Credenciales invalidas."}
                )
                return

            self._enviar_json(
                200,
                {
                    "ok": True,
                    "id": fila["id"],
                    "rol": fila["rol"],
                    "dueno_id": fila["dueno_id"],
                },
            )
        except Exception as exc:
            self._enviar_json(500, {"ok": False, "error": str(exc)})
        finally:
            conn.close()


class Servidor(ThreadingTCPServer):
    allow_reuse_address = True


def main():
    direccion = ("", 8000)
    with Servidor(direccion, Manejador) as servidor:
        print("Servidor iniciado en http://localhost:8000")
        servidor.serve_forever()


if __name__ == "__main__":
    main()
