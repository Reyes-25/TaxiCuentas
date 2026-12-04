import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db
import flota

# Semana de referencia: lunes 2026-11-30 a jueves 2026-12-03
LUNES = "2026-11-30"
MARTES = "2026-12-01"
MIERCOLES = "2026-12-02"
JUEVES = "2026-12-03"
CUOTA = 20.0


class TestFlota(unittest.TestCase):
    def setUp(self):
        self.conn = db.get_connection(":memory:")
        self.conn.executescript(db.ESQUEMA)

        self.dueno_id = self._insertar(
            "INSERT INTO Duenos (nombre, telefono) VALUES (?, ?)", ("Flota Uno", "555-0001")
        )
        self.cobrador_id = self._insertar(
            "INSERT INTO Usuarios (dueno_id, nombre_usuario, contrasena_hash, rol) "
            "VALUES (?, ?, ?, 'COBRADOR')",
            (self.dueno_id, "cobrador1", "hash"),
        )
        self.taxista_id = self._insertar(
            "INSERT INTO Taxistas (dueno_id, nombre, placa, fecha_ingreso) VALUES (?, ?, ?, ?)",
            (self.dueno_id, "Juan Perez", "AAA-111", LUNES),
        )
        self._insertar(
            "INSERT INTO HistorialCuotas (dueno_id, monto, vigente_desde, modificado_por) "
            "VALUES (?, ?, ?, ?)",
            (self.dueno_id, CUOTA, LUNES, self.cobrador_id),
        )

        # Segunda flota, para probar el aislamiento entre dueños
        self.otro_dueno_id = self._insertar(
            "INSERT INTO Duenos (nombre, telefono) VALUES (?, ?)", ("Flota Dos", "555-0002")
        )
        self.otro_taxista_id = self._insertar(
            "INSERT INTO Taxistas (dueno_id, nombre, placa, fecha_ingreso) VALUES (?, ?, ?, ?)",
            (self.otro_dueno_id, "Pedro Gomez", "BBB-222", LUNES),
        )

    def tearDown(self):
        self.conn.close()

    def _insertar(self, sql, params):
        cursor = self.conn.execute(sql, params)
        self.conn.commit()
        return cursor.lastrowid

    def _contar_pagos(self):
        return self.conn.execute("SELECT COUNT(*) FROM Pagos").fetchone()[0]

    def _pagar(self, fecha, monto=CUOTA):
        self._insertar(
            "INSERT INTO Pagos (taxista_id, registrado_por, fecha_cuota, monto) "
            "VALUES (?, ?, ?, ?)",
            (self.taxista_id, self.cobrador_id, fecha, monto),
        )

    def test_ac01_registrar_pago_exitoso(self):
        resultado = flota.registrar_pago(
            self.conn, self.cobrador_id, self.taxista_id, LUNES, CUOTA
        )

        self.assertTrue(resultado)
        pagos = self.conn.execute("SELECT * FROM Pagos").fetchall()
        self.assertEqual(len(pagos), 1)
        self.assertEqual(pagos[0]["taxista_id"], self.taxista_id)
        self.assertEqual(pagos[0]["registrado_por"], self.cobrador_id)
        self.assertEqual(pagos[0]["fecha_cuota"], LUNES)
        self.assertEqual(pagos[0]["monto"], CUOTA)

    def test_ac02_permiso_denegado_otro_dueno(self):
        with self.assertRaises(ValueError) as ctx:
            flota.registrar_pago(
                self.conn, self.cobrador_id, self.otro_taxista_id, LUNES, CUOTA
            )

        self.assertIn("Permiso denegado", str(ctx.exception))
        self.assertEqual(self._contar_pagos(), 0)

    def test_ac04_deuda_dos_dias_sin_pagar(self):
        self._pagar(LUNES)
        self._pagar(MARTES)

        deuda = flota.calcular_deuda(self.conn, self.taxista_id, JUEVES)

        self.assertIsInstance(deuda, float)
        self.assertEqual(deuda, 2 * CUOTA)

    def test_ac04_deuda_con_pago_parcial(self):
        self._pagar(LUNES)
        self._pagar(MARTES)
        self._pagar(MIERCOLES, 12.0)

        deuda = flota.calcular_deuda(self.conn, self.taxista_id, JUEVES)

        # Faltan 8 del miércoles (pago parcial) y 20 del jueves (sin pago)
        self.assertEqual(deuda, (CUOTA - 12.0) + CUOTA)


if __name__ == "__main__":
    unittest.main()
