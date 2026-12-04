import datetime
import json
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler

from socketserver import ThreadingTCPServer

from db import get_connection
from flota import obtener_panel_calendario

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INDEX_PATH = os.path.join(BASE_DIR, "static", "index.html")


class Manejador(BaseHTTPRequestHandler):
    def _enviar(self, codigo, cuerpo, content_type):
        self.send_response(codigo)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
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
            panel = obtener_panel_calendario(conn, dueno_id, fecha_actual)
            self._enviar_json(200, panel)
        except (TypeError, ValueError):
            self._enviar_json(400, {"error": "Parametro dueno_id invalido."})
        except Exception as exc:
            self._enviar_json(500, {"error": str(exc)})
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
