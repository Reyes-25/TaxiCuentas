# Criterios de Aceptación (Acceptance Criteria) - Gestor de Flota de Taxis v1.0

Este documento define las pruebas de aceptación para las funciones del módulo `flota.py`. Se estructuran en Validaciones Exitosas (flujo principal) y Pruebas Negativas (validación de errores y reglas de negocio).

| ID | Función | Escenario | Descripción del Criterio | Resultado Esperado |
| :--- | :--- | :--- | :--- | :--- |
| **AC01** | `registrar_pago` | Validación Exitosa | Registrar un pago válido por un cobrador a un taxista de su misma flota. | Se inserta el registro en la tabla `Pagos` y retorna `True`. |
| **AC02** | `registrar_pago` | Prueba Negativa | Un cobrador intenta registrar un pago para un taxista de **otro dueño** (violación de aislamiento de flota). | Lanza `ValueError` (PermisoDenegado) y no guarda nada. |
| **AC03** | `registrar_pago` | Prueba Negativa | Registrar un pago con monto negativo o igual a cero. | Lanza `ValueError` indicando monto inválido. |
| **AC04** | `calcular_deuda` | Validación Exitosa | Calcular deuda de un taxista que pagó Lunes y Martes, pero la fecha actual es Jueves (debe 2 días). | Retorna un valor flotante con la deuda exacta de los 2 días no pagados. |
| **AC05** | `calcular_deuda` | Validación Exitosa | Calcular deuda de un taxista que pagó toda la semana (L-S). | Retorna `0.0`. |
| **AC06** | `esta_paz_y_salvo` | Validación Exitosa | Evaluar un taxista que tiene registrados los 6 pagos de Lunes a Sábado. | Retorna `True`. |
| **AC07** | `esta_paz_y_salvo` | Prueba Negativa | Evaluar un taxista que debe el día Miércoles. | Retorna `False`. |
| **AC08** | `solicitar_domingo` | Validación Exitosa | Solicitar domingo libre para una fecha que sí corresponde a un domingo. | Crea el registro con estado 'PENDIENTE' y retorna `True`. |
| **AC09** | `solicitar_domingo` | Prueba Negativa | Solicitar domingo para una fecha que es Miércoles. | Lanza `ValueError` indicando que la fecha no es un domingo. |
| **AC10** | `solicitar_domingo` | Prueba Negativa | Solicitar domingo para un taxista que ya tiene una solicitud para ese mismo domingo (violación de restricción UNIQUE). | Lanza `ValueError` por regla `UNIQUE` en base de datos. |
| **AC11** | `aprobar_domingo` | Validación Exitosa | El dueño aprueba el domingo de un taxista que **sí está** en paz y salvo. | Actualiza estado a 'APROBADA' y retorna `True`. |
| **AC12** | `aprobar_domingo` | Prueba Negativa | El dueño intenta aprobar el domingo de un taxista que **NO está** en paz y salvo (deuda pendiente). | Lanza `ValueError` indicando que debe pagar deudas primero. |
| **AC13** | `obtener_panel_calendario` | Validación Exitosa | Generar el panel para un dueño en una semana donde todos sus taxistas están al día. | Retorna una lista de diccionarios con todos los días en 'verde'. |
| **AC14** | `obtener_panel_calendario` | Prueba Negativa | Un dueño intenta ver el panel de la flota de otro dueño (violación de acceso). | Retorna lista vacía o lanza `ValueError` de acceso denegado. |
| **AC15** | `login` | Validación Exitosa | Autenticar usuario con credenciales correctas. | Retorna JSON con rol y dueno_id. |
| **AC16** | `login` | Prueba Negativa | Autenticar usuario con contraseña incorrecta. | Retorna HTTP 401. |
| **AC17** | `registrar_pago` | Validación Exitosa | Pagar la deuda total de un taxista desde el frontend. | Todos los LEDs rojos cambian a verdes. |