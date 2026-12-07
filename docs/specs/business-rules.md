# Reglas de Negocio - TAXICUENTAS v1.2

Este documento define las reglas lógicas del sistema, incluyendo las actualizaciones de roles, estados de tiempo y flujos de pago.

## 1. Roles y Permisos
- **Super Admin:** Puede ver la lista de todos los dueños y entrar a sus paneles. No paga cuotas.
- **Dueño:** Administra su propia flota, edita la cuota diaria, aprueba domingos y ve el panel. Puede añadir taxistas.
- **Cobrador:** Solo puede registrar pagos y ver el panel de su flota asignada. No puede añadir taxistas ni cambiar configuraciones.

## 2. Reglas de Cuota y Pagos
- **Cuota Diaria:** Es un monto fijo por dueño, editable por él mismo.
- **Días Laborables:** Lunes a Sábado. Domingo es día libre condicional.
- **Registro de Pago:** Un pago se puede registrar para un día específico o para cubrir la deuda acumulada. Si se paga más del monto del día, el excedente cubre automáticamente los días adeudados más antiguos.
- **Validación:** No se permite registrar dos pagos para el mismo día. El monto debe ser mayor a 0.

## 3. Reglas de Estado Visual (El Calendario)
El estado de cada día en el panel se calcula dinámicamente basado en la fecha actual, la hora actual y una **Hora Tope** configurable por el dueño (por defecto 18:00).

- **Verde:** El taxista pagó la cuota de ese día.
- **Amarillo:** El día es **hoy**, el taxista **no ha pagado**, y la hora actual es **antes** de la Hora Tope. (Aún está a tiempo de pagar sin penalización).
- **Rojo:** El día es hoy (después de la Hora Tope) o es un día pasado, y el taxista no ha pagado. También aplica al domingo si hay deuda.
- **Gris:** El día está en el futuro (aún no ha llegado).
- **Libre (Azul):** El domingo fue solicitado y aprobado por el dueño.

## 4. Regla de "Paz y Salvo" y Domingo Libre
- **Paz y Salvo:** Un taxista está paz y salvo si tiene pagados todos los días (L-S) de la semana en curso.
- **Solicitud de Domingo:** El taxista solicita el domingo libre. El dueño solo puede aprobarlo si el taxista está paz y salvo.
- **Trabajo en Domingo:** Si el taxista no está paz y salvo, el domingo se marca en rojo y debe cubrir su deuda si quiere trabajar.

## 5. Persistencia
- Toda la información se guarda en un archivo local SQLite (`taxicuentas.db`). No hay base de datos externa ni APIs de terceros.