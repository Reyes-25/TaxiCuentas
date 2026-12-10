import os
import sqlite3
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db
import flota
from seguridad import hashear_contrasena, verificar_contrasena

DATOS_TAXISTA = {
    "cedula": "8-123-456",
    "numero_licencia": "LIC-123456",
    "tipo_licencia": "C, E1",
    "vencimiento_licencia": "2030-12-31",
    "marca_modelo": "Toyota",
    "anio": 2020,
    "cupo": "8T-12345",
}


class TestAdministracion(unittest.TestCase):
    def setUp(self):
        self.conn = db.get_connection(":memory:")
        self.conn.executescript(db.ESQUEMA)
        self.admin_id = self._insertar(
            "INSERT INTO Usuarios (nombre_usuario, nombre, contrasena_hash, rol) "
            "VALUES (?, ?, ?, 'SUPER_ADMIN')",
            ("admin", "Admin Test", hashear_contrasena("admin123")),
        )

    def tearDown(self):
        self.conn.close()

    def _insertar(self, sql, params):
        cursor = self.conn.execute(sql, params)
        self.conn.commit()
        return cursor.lastrowid

    def _crear_y_registrar_dueno(self):
        invitacion = flota.crear_invitacion_registro(
            self.conn, self.admin_id, "Flota Uno", "50761111111"
        )
        resultado = flota.registrar_desde_invitacion(
            self.conn,
            invitacion["token"],
            "flota-uno",
            "clave123",
            "50761111111",
            nombre="Dueno Test",
        )
        return invitacion, resultado

    def test_solo_puede_existir_un_superadmin(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO Usuarios (nombre_usuario, nombre, contrasena_hash, rol) "
                "VALUES (?, ?, ?, 'SUPER_ADMIN')",
                ("otro-admin", "Otro Admin", "hash"),
            )

    def test_invitacion_registro_crea_cuenta_dueno(self):
        invitacion, resultado = self._crear_y_registrar_dueno()

        self.assertEqual(resultado["dueno_id"], invitacion["dueno_id"])
        usuario = self.conn.execute(
            "SELECT dueno_id, nombre_usuario, contrasena_hash, rol FROM Usuarios "
            "WHERE id = ?",
            (resultado["usuario_id"],),
        ).fetchone()
        self.assertEqual(usuario["dueno_id"], invitacion["dueno_id"])
        self.assertEqual(usuario["nombre_usuario"], "flota-uno")
        self.assertEqual(usuario["rol"], "DUENO")
        self.assertTrue(verificar_contrasena("clave123", usuario["contrasena_hash"]))

        self.assertIsNone(flota.obtener_invitacion(self.conn, invitacion["token"]))
        dueno = self.conn.execute(
            "SELECT telefono, activo FROM Duenos WHERE id = ?",
            (invitacion["dueno_id"],),
        ).fetchone()
        self.assertEqual(dueno["telefono"], "50761111111")
        self.assertEqual(dueno["activo"], 1)

    def test_recuperacion_permite_cambiar_contrasena_y_telefono(self):
        _, resultado = self._crear_y_registrar_dueno()
        recuperacion = flota.generar_invitacion_recuperacion(
            self.conn, self.admin_id, resultado["dueno_id"]
        )

        segundo = flota.registrar_desde_invitacion(
            self.conn,
            recuperacion["token"],
            "flota-uno",
            "nueva-clave-456",
            "50769999999",
        )

        self.assertEqual(segundo["usuario_id"], resultado["usuario_id"])
        usuario = self.conn.execute(
            "SELECT contrasena_hash FROM Usuarios WHERE id = ?",
            (resultado["usuario_id"],),
        ).fetchone()
        self.assertTrue(
            verificar_contrasena("nueva-clave-456", usuario["contrasena_hash"])
        )
        self.assertFalse(verificar_contrasena("clave123", usuario["contrasena_hash"]))
        dueno = self.conn.execute(
            "SELECT telefono FROM Duenos WHERE id = ?", (resultado["dueno_id"],)
        ).fetchone()
        self.assertEqual(dueno["telefono"], "50769999999")

    def test_bloquear_dueno_desactiva_acceso_y_borra_sesiones(self):
        _, resultado = self._crear_y_registrar_dueno()
        self.conn.execute(
            "INSERT INTO Sesiones (token_hash, usuario_id, fecha_expiracion) "
            "VALUES ('hash-token', ?, '2999-01-01 00:00:00')",
            (resultado["usuario_id"],),
        )
        self.conn.commit()

        activo = flota.cambiar_estado_dueno(
            self.conn, self.admin_id, resultado["dueno_id"], False
        )

        self.assertFalse(activo)
        dueno = self.conn.execute(
            "SELECT activo FROM Duenos WHERE id = ?", (resultado["dueno_id"],)
        ).fetchone()
        self.assertEqual(dueno["activo"], 0)
        total_sesiones = self.conn.execute("SELECT COUNT(*) FROM Sesiones").fetchone()[0]
        self.assertEqual(total_sesiones, 0)

        lista = flota.obtener_lista_duenos(self.conn)
        self.assertFalse(lista[0]["activo"])
        self.assertEqual(lista[0]["usuario"], "flota-uno")

    def test_recuperacion_no_desbloquea_dueno(self):
        _, resultado = self._crear_y_registrar_dueno()
        flota.cambiar_estado_dueno(self.conn, self.admin_id, resultado["dueno_id"], False)
        recuperacion = flota.generar_invitacion_recuperacion(
            self.conn, self.admin_id, resultado["dueno_id"]
        )

        flota.registrar_desde_invitacion(
            self.conn,
            recuperacion["token"],
            "flota-uno",
            "otra-clave",
            "50769999999",
        )

        dueno = self.conn.execute(
            "SELECT activo, telefono FROM Duenos WHERE id = ?",
            (resultado["dueno_id"],),
        ).fetchone()
        self.assertEqual(dueno["activo"], 0)
        self.assertEqual(dueno["telefono"], "50769999999")

    def test_superadmin_puede_registrar_taxista_en_flota(self):
        _, resultado = self._crear_y_registrar_dueno()
        flota.registrar_taxista(
            self.conn,
            self.admin_id,
            "Juan Perez",
            "ABC-123",
            "50761234567",
            resultado["dueno_id"],
            **DATOS_TAXISTA,
        )

        taxista = self.conn.execute(
            "SELECT dueno_id, nombre FROM Taxistas"
        ).fetchone()
        self.assertEqual(taxista["dueno_id"], resultado["dueno_id"])
        self.assertEqual(taxista["nombre"], "Juan Perez")

    def test_superadmin_puede_registrar_pago_en_cualquier_flota(self):
        _, resultado = self._crear_y_registrar_dueno()
        flota.registrar_taxista(
            self.conn,
            self.admin_id,
            "Juan Perez",
            "ABC-123",
            None,
            resultado["dueno_id"],
            **DATOS_TAXISTA,
        )
        taxista_id = self.conn.execute("SELECT id FROM Taxistas").fetchone()["id"]
        self.conn.execute(
            "UPDATE Taxistas SET fecha_ingreso = ? WHERE id = ?",
            ("2026-11-30", taxista_id),
        )
        fecha = datetime.now().date().isoformat()
        self.conn.execute(
            "INSERT INTO HistorialCuotas "
            "(dueno_id, monto, vigente_desde, modificado_por) VALUES (?, ?, ?, ?)",
            (resultado["dueno_id"], 20.0, fecha, self.admin_id),
        )
        self.conn.commit()

        flota.registrar_pago(
            self.conn, self.admin_id, taxista_id, fecha, 20.0
        )

        total = self.conn.execute("SELECT SUM(monto) FROM Pagos").fetchone()[0]
        self.assertEqual(total, 20.0)


if __name__ == "__main__":
    unittest.main()
