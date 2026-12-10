import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db
import flota

# Semana de referencia: lunes 2026-11-30 a domingo 2026-12-06
LUNES = "2026-11-30"
MARTES = "2026-12-01"
MIERCOLES = "2026-12-02"
JUEVES = "2026-12-03"
VIERNES = "2026-12-04"
SABADO = "2026-12-05"
DOMINGO = "2026-12-06"
CUOTA = 20.0


class TestFlota(unittest.TestCase):
    def setUp(self):
        self.conn = db.get_connection(":memory:")
        self.conn.executescript(db.ESQUEMA)

        self.dueno_id = self._insertar(
            "INSERT INTO Duenos (nombre, telefono) VALUES (?, ?)", ("Flota Uno", "555-0001")
        )
        self.cobrador_id = self._insertar(
            "INSERT INTO Usuarios (dueno_id, nombre_usuario, nombre, contrasena_hash, rol) "
            "VALUES (?, ?, ?, ?, 'COBRADOR')",
            (self.dueno_id, "cobrador1", "Cobrador Test", "hash"),
        )
        self.usuario_dueno_id = self._insertar(
            "INSERT INTO Usuarios (dueno_id, nombre_usuario, nombre, contrasena_hash, rol) "
            "VALUES (?, ?, ?, ?, 'DUENO')",
            (self.dueno_id, "dueno1", "Dueno Test", "hash"),
        )
        self.taxista_id = self._insertar(
            "INSERT INTO Taxistas (dueno_id, nombre, placa, fecha_ingreso, cedula, "
            "numero_licencia, tipo_licencia, vencimiento_licencia, marca_modelo, anio, cupo) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self.dueno_id, "Juan Perez", "AAA-111", LUNES, "8-123-456",
                "LIC-100001", "C", "2030-12-31", "Toyota Corolla", 2020, "CUPO-001",
            ),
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
            "INSERT INTO Taxistas (dueno_id, nombre, placa, fecha_ingreso, cedula, "
            "numero_licencia, tipo_licencia, vencimiento_licencia, marca_modelo, anio, cupo) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self.otro_dueno_id, "Pedro Gomez", "BBB-222", LUNES, "4-789-012",
                "LIC-200002", "C", "2031-06-30", "Hyundai Accent", 2019, "CUPO-002",
            ),
        )

    def tearDown(self):
        self.conn.close()

    # --- Métodos Auxiliares ---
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

    def _solicitar_domingo(self):
        flota.solicitar_domingo(self.conn, self.taxista_id, DOMINGO)
        fila = self.conn.execute(
            "SELECT id FROM SolicitudesDomingo WHERE taxista_id = ? AND fecha_domingo = ?",
            (self.taxista_id, DOMINGO),
        ).fetchone()
        return fila["id"]

    def _estado_solicitud(self, solicitud_id):
        return self.conn.execute(
            "SELECT estado FROM SolicitudesDomingo WHERE id = ?", (solicitud_id,)
        ).fetchone()["estado"]

    # --- Pruebas de Aceptación ---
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

    def test_registrar_pago_duplicado_lanza_error(self):
        flota.registrar_pago(
            self.conn, self.cobrador_id, self.taxista_id, LUNES, CUOTA
        )

        with self.assertRaises(ValueError) as ctx:
            flota.registrar_pago(
                self.conn, self.cobrador_id, self.taxista_id, LUNES, CUOTA
            )

        self.assertIn("ya pago", str(ctx.exception))
        self.assertEqual(self._contar_pagos(), 1)

    def test_pago_parcial_de_cobrador_debe_pedirse_como_abono(self):
        with self.assertRaises(ValueError) as ctx:
            flota.registrar_pago(
                self.conn, self.cobrador_id, self.taxista_id, LUNES, 15.0,
                exigir_cuota_completa=True,
            )

        self.assertIn("abono", str(ctx.exception))
        self.assertEqual(self._contar_pagos(), 0)

        # El pago completo de la cuota sí se acepta
        self.assertTrue(
            flota.registrar_pago(
                self.conn, self.cobrador_id, self.taxista_id, LUNES, CUOTA,
                exigir_cuota_completa=True,
            )
        )

    def test_saldar_deuda_con_fecha_ya_pagada_usa_primera_pendiente(self):
        hoy = datetime.date.today().isoformat()
        self._pagar(LUNES)
        deuda = flota.calcular_deuda(self.conn, self.taxista_id, hoy)

        resultado = flota.registrar_pago(
            self.conn, self.cobrador_id, self.taxista_id, LUNES, deuda, saldar_deuda=True
        )

        self.assertTrue(resultado)
        self.assertEqual(flota.calcular_deuda(self.conn, self.taxista_id, hoy), 0.0)

    def test_registrar_pago_con_deuda_total_cubre_dias_atrasados(self):
        deuda = flota.calcular_deuda(self.conn, self.taxista_id, MARTES)
        self.assertEqual(deuda, 2 * CUOTA)

        flota.registrar_pago(
            self.conn, self.cobrador_id, self.taxista_id, MARTES, deuda
        )

        self.assertEqual(flota.calcular_deuda(self.conn, self.taxista_id, MARTES), 0.0)
        panel = flota.obtener_panel_calendario(self.conn, self.dueno_id, MARTES)
        self.assertEqual(panel[0]["dias"]["Lunes"], "verde")
        self.assertEqual(panel[0]["dias"]["Martes"], "verde")

    def test_registrar_pago_fecha_invalida(self):
        with self.assertRaises(ValueError) as ctx:
            flota.registrar_pago(
                self.conn, self.cobrador_id, self.taxista_id, "30-11-2026", CUOTA
            )

        self.assertIn("AAAA-MM-DD", str(ctx.exception))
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

    def test_ac06_paz_y_salvo_exitoso(self):
        for dia in (LUNES, MARTES, MIERCOLES, JUEVES, VIERNES, SABADO):
            self._pagar(dia)

        self.assertTrue(flota.esta_paz_y_salvo(self.conn, self.taxista_id, LUNES))

    def test_ac08_solicitar_domingo(self):
        resultado = flota.solicitar_domingo(self.conn, self.taxista_id, DOMINGO)

        self.assertTrue(resultado)
        solicitudes = self.conn.execute("SELECT * FROM SolicitudesDomingo").fetchall()
        self.assertEqual(len(solicitudes), 1)
        self.assertEqual(solicitudes[0]["taxista_id"], self.taxista_id)
        self.assertEqual(solicitudes[0]["fecha_domingo"], DOMINGO)
        self.assertEqual(solicitudes[0]["estado"], "PENDIENTE")

    def test_ac09_solicitar_domingo_fecha_invalida(self):
        with self.assertRaises(ValueError) as ctx:
            flota.solicitar_domingo(self.conn, self.taxista_id, MIERCOLES)

        self.assertIn("domingo", str(ctx.exception))
        total = self.conn.execute("SELECT COUNT(*) FROM SolicitudesDomingo").fetchone()[0]
        self.assertEqual(total, 0)

    def test_ac11_aprobar_domingo_exitoso(self):
        for dia in (LUNES, MARTES, MIERCOLES, JUEVES, VIERNES, SABADO):
            self._pagar(dia)
        solicitud_id = self._solicitar_domingo()

        resultado = flota.aprobar_domingo(self.conn, self.usuario_dueno_id, solicitud_id)

        self.assertTrue(resultado)
        self.assertEqual(self._estado_solicitud(solicitud_id), "APROBADA")

    def test_ac12_aprobar_domingo_sin_paz_y_salvo(self):
        solicitud_id = self._solicitar_domingo()

        with self.assertRaises(ValueError) as ctx:
            flota.aprobar_domingo(self.conn, self.usuario_dueno_id, solicitud_id)

        self.assertIn("paz y salvo", str(ctx.exception))
        self.assertEqual(self._estado_solicitud(solicitud_id), "PENDIENTE")

    def test_panel_incluye_telefono_whatsapp(self):
        self.conn.execute(
            "UPDATE Taxistas SET telefono_whatsapp = ? WHERE id = ?",
            ("50761234567", self.taxista_id),
        )

        panel = flota.obtener_panel_calendario(self.conn, self.dueno_id, LUNES)
        otro_panel = flota.obtener_panel_calendario(self.conn, self.otro_dueno_id, LUNES)

        self.assertEqual(len(panel), 1)
        self.assertEqual(panel[0]["nombre"], "Juan Perez")
        self.assertEqual(panel[0]["telefono_whatsapp"], "50761234567")
        self.assertEqual(len(panel[0]["dias"]), 7)
        self.assertIsNone(otro_panel[0]["telefono_whatsapp"])

    def _fila_abono(self, solicitud_id):
        return self.conn.execute(
            "SELECT * FROM SolicitudesAbono WHERE id = ?", (solicitud_id,)
        ).fetchone()

    def test_ac21_solicitar_abono_exitoso(self):
        solicitud_id = flota.solicitar_abono(
            self.conn, self.cobrador_id, self.taxista_id, 5.0
        )

        fila = self._fila_abono(solicitud_id)
        self.assertEqual(fila["taxista_id"], self.taxista_id)
        self.assertEqual(fila["cobrador_id"], self.cobrador_id)
        self.assertEqual(fila["monto"], 5.0)
        self.assertEqual(fila["estado"], "PENDIENTE")
        self.assertIsNone(fila["aprobado_por"])
        # Solicitar no registra ningún pago todavía
        self.assertEqual(self._contar_pagos(), 0)

    def test_ac22_aprobar_abono_exitoso(self):
        solicitud_id = flota.solicitar_abono(
            self.conn, self.cobrador_id, self.taxista_id, 5.0
        )
        deuda_antes = flota.calcular_deuda(self.conn, self.taxista_id, JUEVES)

        resultado = flota.aprobar_abono(self.conn, self.usuario_dueno_id, solicitud_id)

        self.assertTrue(resultado)
        fila = self._fila_abono(solicitud_id)
        self.assertEqual(fila["estado"], "APROBADA")
        self.assertEqual(fila["aprobado_por"], self.usuario_dueno_id)
        self.assertIsNotNone(fila["fecha_aprobacion"])

        pagos = self.conn.execute("SELECT * FROM Pagos").fetchall()
        self.assertEqual(len(pagos), 1)
        self.assertEqual(pagos[0]["registrado_por"], self.cobrador_id)
        self.assertEqual(pagos[0]["fecha_cuota"], LUNES)
        self.assertEqual(pagos[0]["monto"], 5.0)
        self.assertEqual(
            flota.calcular_deuda(self.conn, self.taxista_id, JUEVES), deuda_antes - 5.0
        )

        # Una solicitud ya resuelta no se puede aprobar de nuevo
        with self.assertRaises(ValueError):
            flota.aprobar_abono(self.conn, self.usuario_dueno_id, solicitud_id)
        self.assertEqual(self._contar_pagos(), 1)

    def test_ac23_rechazar_abono(self):
        solicitud_id = flota.solicitar_abono(
            self.conn, self.cobrador_id, self.taxista_id, 5.0
        )

        resultado = flota.rechazar_abono(self.conn, self.usuario_dueno_id, solicitud_id)

        self.assertTrue(resultado)
        fila = self._fila_abono(solicitud_id)
        self.assertEqual(fila["estado"], "RECHAZADA")
        self.assertEqual(fila["aprobado_por"], self.usuario_dueno_id)
        self.assertEqual(self._contar_pagos(), 0)

    def test_exoneracion_aprobada_quita_deuda_y_pone_led_exonerado(self):
        exoneracion_id = flota.solicitar_exoneracion(
            self.conn, self.taxista_id, MARTES, "Acuerdo por avería"
        )

        # Pendiente: todavía no exonera
        self.assertEqual(flota.calcular_deuda(self.conn, self.taxista_id, MIERCOLES), 3 * CUOTA)

        self.assertTrue(
            flota.aprobar_exoneracion(self.conn, self.usuario_dueno_id, exoneracion_id)
        )

        self.assertEqual(flota.calcular_deuda(self.conn, self.taxista_id, MIERCOLES), 2 * CUOTA)
        panel = flota.obtener_panel_calendario(self.conn, self.dueno_id, MIERCOLES, "20:00")
        self.assertEqual(panel[0]["dias"]["Martes"], "exonerado")
        self.assertEqual(panel[0]["dias"]["Miércoles"], "rojo")

    def test_panel_distingue_futuro_y_acuerdo_ingreso(self):
        self.conn.execute(
            """
            INSERT INTO Exoneraciones
                (taxista_id, fecha, motivo, aprobado_por, fecha_aprobacion)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                self.taxista_id,
                JUEVES,
                flota.MOTIVO_ACUERDO_REGISTRO_TARDIO,
                self.usuario_dueno_id,
                MIERCOLES,
            ),
        )

        panel = flota.obtener_panel_calendario(self.conn, self.dueno_id, MIERCOLES, "20:00")

        self.assertEqual(panel[0]["dias"]["Jueves"], "acuerdo_ingreso")
        self.assertEqual(panel[0]["dias"]["Viernes"], "futuro")

    def test_registro_tardio_con_acuerdo_exonera_hoy(self):
        hoy = datetime.date.today().isoformat()
        flota.registrar_taxista(
            self.conn,
            self.usuario_dueno_id,
            "Taxista Tardio",
            "zzz-999",
            None,
            cedula="8-999-999",
            numero_licencia="LIC-999999",
            tipo_licencia="C",
            vencimiento_licencia="2030-12-31",
            marca_modelo="Toyota Yaris",
            anio=2021,
            cupo="cupo-999",
            paga_dia_actual=False,
        )

        taxista = self.conn.execute(
            "SELECT id, fecha_ingreso, placa, cupo FROM Taxistas "
            "WHERE cedula = '8-999-999'"
        ).fetchone()
        self.assertEqual(taxista["fecha_ingreso"], hoy)
        self.assertEqual(taxista["placa"], "ZZZ-999")
        self.assertEqual(taxista["cupo"], "CUPO-999")

        exoneracion = self.conn.execute(
            "SELECT fecha, motivo, aprobado_por FROM Exoneraciones "
            "WHERE taxista_id = ?",
            (taxista["id"],),
        ).fetchone()
        self.assertEqual(exoneracion["fecha"], hoy)
        self.assertEqual(exoneracion["motivo"], flota.MOTIVO_ACUERDO_REGISTRO_TARDIO)
        self.assertIsNotNone(exoneracion["aprobado_por"])
        self.assertEqual(flota.calcular_deuda(self.conn, taxista["id"], hoy), 0.0)

        panel = flota.obtener_panel_calendario(self.conn, self.dueno_id, hoy)
        fila = next(item for item in panel if item["taxista_id"] == taxista["id"])
        nombres_dias = [
            "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo",
        ]
        dia_hoy = nombres_dias[datetime.date.today().weekday()]
        self.assertEqual(fila["dias"][dia_hoy], "acuerdo_ingreso")

    def test_aprobar_exoneracion_de_otra_flota_es_denegado(self):
        exoneracion_id = flota.solicitar_exoneracion(
            self.conn, self.otro_taxista_id, MARTES, "Acuerdo"
        )

        with self.assertRaises(ValueError) as ctx:
            flota.aprobar_exoneracion(self.conn, self.usuario_dueno_id, exoneracion_id)

        self.assertIn("Permiso denegado", str(ctx.exception))

    def test_bloquear_taxista_solo_afecta_su_flota(self):
        self.assertTrue(flota.bloquear_taxista(self.conn, self.dueno_id, self.taxista_id))

        activo = self.conn.execute(
            "SELECT activo FROM Taxistas WHERE id = ?", (self.taxista_id,)
        ).fetchone()["activo"]
        self.assertEqual(activo, 0)

        panel = flota.obtener_panel_calendario(self.conn, self.dueno_id, LUNES)
        self.assertNotIn(self.taxista_id, [fila["taxista_id"] for fila in panel])

        with self.assertRaises(ValueError):
            flota.bloquear_taxista(self.conn, self.dueno_id, self.otro_taxista_id)

        otro_activo = self.conn.execute(
            "SELECT activo FROM Taxistas WHERE id = ?", (self.otro_taxista_id,)
        ).fetchone()["activo"]
        self.assertEqual(otro_activo, 1)

    def test_desbloquear_taxista_y_listar_bloqueados(self):
        self.assertTrue(flota.bloquear_taxista(self.conn, self.dueno_id, self.taxista_id))
        bloqueados = flota.obtener_taxistas_bloqueados(self.conn, self.dueno_id)
        self.assertEqual([fila["id"] for fila in bloqueados], [self.taxista_id])

        self.assertTrue(
            flota.desbloquear_taxista(self.conn, self.dueno_id, self.taxista_id)
        )
        activo = self.conn.execute(
            "SELECT activo FROM Taxistas WHERE id = ?", (self.taxista_id,)
        ).fetchone()["activo"]
        self.assertEqual(activo, 1)
        self.assertEqual(flota.obtener_taxistas_bloqueados(self.conn, self.dueno_id), [])

    def test_eliminar_taxista_permanente_solo_si_esta_bloqueado(self):
        with self.assertRaises(ValueError) as ctx:
            flota.eliminar_taxista_permanente(
                self.conn, self.dueno_id, self.taxista_id
            )
        self.assertIn("bloqueado", str(ctx.exception))

        self._pagar(LUNES)
        self._insertar(
            "INSERT INTO SolicitudesDomingo (taxista_id, fecha_domingo) VALUES (?, ?)",
            (self.taxista_id, DOMINGO),
        )
        self._insertar(
            "INSERT INTO SolicitudesAbono "
            "(taxista_id, cobrador_id, monto, fecha_solicitud) VALUES (?, ?, ?, ?)",
            (self.taxista_id, self.cobrador_id, 5.0, LUNES),
        )
        self._insertar(
            "INSERT INTO Exoneraciones (taxista_id, fecha, motivo) VALUES (?, ?, ?)",
            (self.taxista_id, MARTES, "Acuerdo"),
        )
        flota.bloquear_taxista(self.conn, self.dueno_id, self.taxista_id)

        self.assertTrue(
            flota.eliminar_taxista_permanente(
                self.conn, self.dueno_id, self.taxista_id
            )
        )
        self.assertIsNone(
            self.conn.execute(
                "SELECT id FROM Taxistas WHERE id = ?", (self.taxista_id,)
            ).fetchone()
        )
        for tabla in (
            "Pagos",
            "SolicitudesDomingo",
            "SolicitudesAbono",
            "Exoneraciones",
        ):
            self.assertEqual(
                self.conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0],
                0,
                tabla,
            )
        self.assertIsNotNone(
            self.conn.execute(
                "SELECT id FROM Taxistas WHERE id = ?", (self.otro_taxista_id,)
            ).fetchone()
        )

    def test_exonerar_dia_dueno_aprueba_directamente(self):
        exoneracion_id = flota.exonerar_dia(
            self.conn,
            self.usuario_dueno_id,
            self.taxista_id,
            MARTES,
            "Avería del vehículo",
        )

        exoneracion = self.conn.execute(
            "SELECT aprobado_por, motivo FROM Exoneraciones WHERE id = ?",
            (exoneracion_id,),
        ).fetchone()
        self.assertEqual(exoneracion["aprobado_por"], self.usuario_dueno_id)
        self.assertEqual(exoneracion["motivo"], "Avería del vehículo")
        self.assertEqual(
            flota.calcular_deuda(self.conn, self.taxista_id, MIERCOLES),
            2 * CUOTA,
        )
        panel = flota.obtener_panel_calendario(
            self.conn, self.dueno_id, MIERCOLES, "20:00"
        )
        self.assertEqual(panel[0]["dias"]["Martes"], "exonerado")

        with self.assertRaises(ValueError):
            flota.exonerar_dia(
                self.conn, self.cobrador_id, self.taxista_id, JUEVES, "No permitido"
            )

    def test_eliminar_flota_borra_todos_sus_datos(self):
        self._pagar(LUNES)
        self._insertar(
            "INSERT INTO SolicitudesDomingo (taxista_id, fecha_domingo) VALUES (?, ?)",
            (self.taxista_id, DOMINGO),
        )
        self._insertar(
            "INSERT INTO Configuracion (dueno_id, hora_tope) VALUES (?, ?)",
            (self.dueno_id, "18:00"),
        )
        self._insertar(
            "INSERT INTO SolicitudesAbono "
            "(taxista_id, cobrador_id, monto, fecha_solicitud) VALUES (?, ?, ?, ?)",
            (self.taxista_id, self.cobrador_id, 5.0, LUNES),
        )
        self._insertar(
            "INSERT INTO Exoneraciones (taxista_id, fecha, motivo) VALUES (?, ?, ?)",
            (self.taxista_id, MARTES, "Acuerdo"),
        )
        self._insertar(
            "INSERT INTO Sesiones (token_hash, usuario_id, fecha_expiracion) "
            "VALUES (?, ?, ?)",
            ("token-eliminar", self.usuario_dueno_id, "2030-01-01 00:00"),
        )
        self._insertar(
            "INSERT INTO Invitaciones (token_hash, dueno_id, fecha_expiracion) "
            "VALUES (?, ?, ?)",
            ("inv-eliminar", self.dueno_id, "2030-01-01 00:00"),
        )

        self.assertTrue(flota.eliminar_flota(self.conn, self.dueno_id))

        self.assertIsNone(
            self.conn.execute("SELECT id FROM Duenos WHERE id = ?", (self.dueno_id,)).fetchone()
        )
        self.assertIsNone(
            self.conn.execute("SELECT id FROM Taxistas WHERE id = ?", (self.taxista_id,)).fetchone()
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM Usuarios WHERE dueno_id = ?", (self.dueno_id,)
            ).fetchone()[0],
            0,
        )
        for tabla in (
            "Pagos",
            "SolicitudesDomingo",
            "SolicitudesAbono",
            "Exoneraciones",
            "HistorialCuotas",
            "Configuracion",
            "Sesiones",
            "Invitaciones",
        ):
            self.assertEqual(
                self.conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0],
                0,
                tabla,
            )
        self.assertIsNotNone(
            self.conn.execute(
                "SELECT id FROM Taxistas WHERE id = ?", (self.otro_taxista_id,)
            ).fetchone()
        )


if __name__ == "__main__":
    unittest.main()
