# Modelo de datos - Gestor de Flota de Taxis v1.0

Este documento describe **qué información guarda el sistema** y **cómo se relaciona**.
Es un diseño lógico: no incluye código SQL ni Python.

**Base de datos:** SQLite (incluida en Python).

> **Nota sobre los tipos:** SQLite guarda los datos con pocos tipos reales.
> En este documento usamos nombres más claros:
> - `BOOLEAN` se guarda como número: 0 = no, 1 = sí.
> - `DATE` se guarda como texto en formato `AAAA-MM-DD`.
> - La hora se guarda como texto en formato `HH:MM`.
> - Las fechas con hora se guardan como texto `AAAA-MM-DD HH:MM`.

---

## 1. Lista de tablas

| # | Tabla | Para qué sirve |
|---|---|---|
| 1 | `Duenos` | Cada dueño de flota (cada cliente del sistema) |
| 2 | `Usuarios` | Las personas que entran a la app: Super Admin, Dueño y Cobrador |
| 3 | `Taxistas` | Los conductores de cada flota |
| 4 | `Pagos` | Cada pago que registra un cobrador |
| 5 | `SolicitudesDomingo` | Las solicitudes de domingo libre y su respuesta |
| 6 | `Configuracion` | Los ajustes de cada dueño (hora tope de pago y zona horaria) |
| 7 | `HistorialCuotas` | El monto de la cuota diaria y cuándo cambió |

---

## 2. Detalle de cada tabla

**Claves:** PK = llave primaria (identifica cada fila, no se repite).
FK = llave foránea (apunta a otra tabla para relacionarlas).

### 2.1 `Duenos`

| Campo | Tipo | Clave | Descripción |
|---|---|---|---|
| `id` | INTEGER | **PK** | Número único del dueño |
| `nombre` | TEXT | | Nombre del dueño o de su empresa |
| `telefono` | TEXT | | Teléfono de contacto |
| `activo` | BOOLEAN | | 1 = puede usar el sistema, 0 = suspendido |
| `fecha_creacion` | DATE | | Día en que el Super Admin lo registró |

### 2.2 `Usuarios`

| Campo | Tipo | Clave | Descripción |
|---|---|---|---|
| `id` | INTEGER | **PK** | Número único del usuario |
| `dueno_id` | INTEGER | **FK** → `Duenos.id` | Flota a la que pertenece. Vacío solo para el Super Admin |
| `nombre_usuario` | TEXT | | Nombre para iniciar sesión (único) |
| `contrasena_hash` | TEXT | | Contraseña protegida. Nunca se guarda la contraseña real |
| `rol` | TEXT | | `SUPER_ADMIN`, `DUENO` o `COBRADOR` |
| `activo` | BOOLEAN | | 1 = puede entrar, 0 = bloqueado |

### 2.3 `Taxistas`

| Campo | Tipo | Clave | Descripción |
|---|---|---|---|
| `id` | INTEGER | **PK** | Número único del taxista |
| `dueno_id` | INTEGER | **FK** → `Duenos.id` | Dueño de la flota donde trabaja |
| `nombre` | TEXT | | Nombre del taxista |
| `placa` | TEXT | | Placa del taxi |
| `telefono_whatsapp` | TEXT | | Número con código de país, para el enlace directo a WhatsApp |
| `fecha_ingreso` | DATE | | Desde cuándo empieza a deber cuota |
| `activo` | BOOLEAN | | 1 = sigue en la flota, 0 = ya no trabaja |

### 2.4 `Pagos`

| Campo | Tipo | Clave | Descripción |
|---|---|---|---|
| `id` | INTEGER | **PK** | Número único del pago |
| `taxista_id` | INTEGER | **FK** → `Taxistas.id` | Quién pagó |
| `registrado_por` | INTEGER | **FK** → `Usuarios.id` | Cobrador (o dueño) que anotó el pago |
| `fecha_cuota` | DATE | | Día de la cuota que se está pagando |
| `monto` | REAL | | Dinero recibido |
| `fecha_hora_registro` | TEXT | | Momento exacto en que se anotó el pago |

### 2.5 `SolicitudesDomingo`

| Campo | Tipo | Clave | Descripción |
|---|---|---|---|
| `id` | INTEGER | **PK** | Número único de la solicitud |
| `taxista_id` | INTEGER | **FK** → `Taxistas.id` | Quién pide el domingo libre |
| `fecha_domingo` | DATE | | Domingo que se pide (debe ser un domingo) |
| `estado` | TEXT | | `PENDIENTE`, `APROBADA` o `RECHAZADA` |
| `fecha_solicitud` | DATE | | Día en que se hizo la solicitud |
| `resuelta_por` | INTEGER | **FK** → `Usuarios.id` | Dueño que aprobó o rechazó. Vacío mientras esté pendiente |
| `fecha_resolucion` | DATE | | Día en que se respondió |
| `paz_y_salvo_verificado` | BOOLEAN | | 1 si al aprobar el taxista estaba en paz y salvo |
| `motivo_rechazo` | TEXT | | Razón del rechazo (opcional) |

### 2.6 `Configuracion`

Una sola fila por dueño.

| Campo | Tipo | Clave | Descripción |
|---|---|---|---|
| `dueno_id` | INTEGER | **PK** y **FK** → `Duenos.id` | Dueño al que pertenecen los ajustes |
| `hora_tope` | TEXT | | Hora límite de pago del día (ejemplo: `18:00`) |
| `zona_horaria` | TEXT | | Zona horaria de la flota (ejemplo: `America/Panama`) |

### 2.7 `HistorialCuotas`

| Campo | Tipo | Clave | Descripción |
|---|---|---|---|
| `id` | INTEGER | **PK** | Número único del registro |
| `dueno_id` | INTEGER | **FK** → `Duenos.id` | Dueño que fijó la cuota |
| `monto` | REAL | | Monto de la cuota diaria |
| `vigente_desde` | DATE | | Primer día en que rige este monto |
| `modificado_por` | INTEGER | **FK** → `Usuarios.id` | Quién hizo el cambio |

---

## 3. Cómo se relacionan las tablas

| Relación | Significa |
|---|---|
| `Duenos` 1 → N `Usuarios` | Un dueño tiene varios usuarios (él y sus cobradores) |
| `Duenos` 1 → N `Taxistas` | Un dueño tiene varios taxistas |
| `Duenos` 1 → 1 `Configuracion` | Un dueño tiene un solo grupo de ajustes |
| `Duenos` 1 → N `HistorialCuotas` | Un dueño puede cambiar la cuota muchas veces |
| `Taxistas` 1 → N `Pagos` | Un taxista tiene muchos pagos |
| `Taxistas` 1 → N `SolicitudesDomingo` | Un taxista puede pedir muchos domingos |
| `Usuarios` 1 → N `Pagos` | Un cobrador registra muchos pagos |
| `Usuarios` 1 → N `SolicitudesDomingo` | Un dueño resuelve muchas solicitudes |

---

## 4. Decisiones de diseño

- **La deuda no se guarda, se calcula.** Deuda = cuotas vencidas - pagos recibidos.
  Así nunca queda un número desactualizado ni distinto del real.
- **La cuota tiene historial.** Si el dueño cambia la cuota hoy, los días pasados
  se siguen calculando con el monto que regía en ese momento.
- **Paz y salvo** = de lunes a sábado de la semana, cada día tiene pagada su cuota completa.
- **Color del día en el calendario** (gris, verde, amarillo, rojo o azul): se calcula
  con los pagos, la hora tope y la fecha y hora actuales. No se guarda.
- **Una sola solicitud por taxista y domingo:** no puede haber dos solicitudes
  del mismo taxista para la misma fecha.
- **Reglas que revisa `flota.py` antes de guardar:** el domingo solo se aprueba
  si el taxista está en paz y salvo, y `fecha_domingo` debe ser realmente un domingo.

---

## 5. Cómo se garantiza que un cobrador solo registre pagos de la flota de su dueño

Cada cobrador es una fila de `Usuarios` con un `dueno_id` que lo une a su dueño,
y cada taxista tiene su propio `dueno_id` en `Taxistas`. Cuando el cobrador inicia
sesión, el sistema guarda a qué dueño pertenece y **nunca se lo pregunta ni lo
acepta desde la pantalla**, para que nadie pueda hacerse pasar por otra flota.
Al registrar un pago, `flota.py` busca el taxista y compara su `dueno_id` con el
del cobrador: si no coinciden, rechaza el pago con un mensaje y no guarda nada.
La misma comparación se usa en las consultas, así el cobrador solo ve los taxistas
de su flota. Además, la base de datos usa llaves foráneas activadas, para que
un pago no pueda apuntar a un taxista o usuario que no existe.
