# Especificación de API - TAXICUENTAS

Esta API es servida por el archivo `app.py` utilizando la librería estándar `http.server`. Devuelve respuestas en formato JSON.

## 1. Obtener Panel de Flota (GET /api/panel)

**Descripción:** Devuelve el estado actual del calendario (LEDs) y la deuda de todos los taxistas activos de un dueño.

**Parámetros de consulta:**
- `dueno_id` (opcional, entero): ID del dueño. Si no se envía, el sistema toma al primer dueño activo de la base de datos.

**Respuesta Exitosa (200 OK):**
Devuelve un arreglo de objetos JSON. Cada objeto representa un taxista.

```json
[
  {
    "nombre": "Juan Perez",
    "deuda": 30.0,
    "telefono_whatsapp": "50761234567",
    "dias": {
      "Lunes": "verde",
      "Martes": "verde",
      "Miércoles": "rojo",
      "Jueves": "rojo",
      "Viernes": "rojo",
      "Sábado": "verde",
      "Domingo": "libre"
    }
  }
]

## 2. Iniciar Sesión (POST /api/login)
**Descripción:** Autentica a un usuario.
**Cuerpo (JSON):** `{"usuario": "cobrador", "contrasena": "123"}`
**Respuesta (200 OK):** `{"id": 1, "rol": "COBRADOR", "dueno_id": 1}`

## 3. Registrar Pago (POST /api/pagos)
**Descripción:** Registra el pago de una cuota diaria.
**Cuerpo (JSON):** `{"taxista_id": 1, "fecha_cuota": "2026-12-07", "monto": 15.0}`
**Respuesta (200 OK):** `{"mensaje": "Pago registrado exitosamente"}`