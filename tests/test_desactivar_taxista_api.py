import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app
import db
from seguridad import hash_token


class TestDesactivarTaxistaAPI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "test.db")
        db.inicializar_db(self.path)
        conn = db.get_connection(self.path)
        conn.executescript(
            """
            INSERT INTO Duenos (id, nombre) VALUES (1, 'Uno'), (2, 'Dos');
            INSERT INTO Usuarios (id, dueno_id, nombre_usuario, contrasena_hash, rol)
            VALUES (1, 1, 'dueno', 'hash', 'DUENO'),
                   (2, 1, 'cobrador', 'hash', 'COBRADOR'),
                   (3, NULL, 'admin', 'hash', 'SUPER_ADMIN');
            INSERT INTO Taxistas (id, dueno_id, nombre, placa, fecha_ingreso)
            VALUES (1, 1, 'Juan', 'AAA', '2026-01-01'),
                   (2, 2, 'Pedro', 'BBB', '2026-01-01');
            """
        )
        for usuario_id, token in ((1, "dueno"), (2, "cobrador"), (3, "admin")):
            conn.execute(
                "INSERT INTO Sesiones (token_hash, usuario_id, fecha_expiracion) "
                "VALUES (?, ?, '2999-01-01 00:00:00')",
                (hash_token(token), usuario_id),
            )
        conn.commit()
        conn.close()
        self.patcher = patch.object(app, "get_connection", lambda: db.get_connection(self.path))
        self.patcher.start()
        self.server = app.Servidor(("127.0.0.1", 0), app.Manejador)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.patcher.stop()
        self.tmp.cleanup()

    def request(self, method, path, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1])
        headers = {"Authorization": "Bearer " + token} if token else {}
        conn.request(method, path, headers=headers)
        response = conn.getresponse()
        body = response.read()
        result = (response.status, dict(response.getheaders()), json.loads(body) if body else None)
        conn.close()
        return result

    def test_endpoint_autorizacion_y_desactivacion(self):
        for token, status in ((None, 401), ("cobrador", 403), ("admin", 403)):
            with self.subTest(token=token):
                self.assertEqual(self.request("DELETE", "/api/taxistas/1", token)[0], status)
        self.assertEqual(self.request("DELETE", "/api/taxistas/2", "dueno")[0], 400)
        self.assertEqual(self.request("DELETE", "/api/taxistas/999", "dueno")[0], 400)
        self.assertEqual(self.request("DELETE", "/api/taxistas/no", "dueno")[0], 404)
        self.assertEqual(self.request("DELETE", "/api/taxistas/1", "dueno")[0], 200)
        self.assertEqual(self.request("DELETE", "/api/taxistas/1", "dueno")[0], 400)
        conn = db.get_connection(self.path)
        estados = [row["activo"] for row in conn.execute("SELECT activo FROM Taxistas ORDER BY id")]
        conn.close()
        self.assertEqual(estados, [0, 1])

    def test_options_permite_delete(self):
        status, headers, _ = self.request("OPTIONS", "/api/taxistas/1")
        self.assertEqual(status, 204)
        self.assertIn("DELETE", headers["Access-Control-Allow-Methods"])


if __name__ == "__main__":
    unittest.main()
