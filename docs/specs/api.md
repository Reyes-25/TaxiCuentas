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