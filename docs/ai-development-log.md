# AI Development Log - Proyecto Gestor de Flota de Taxis

## Definición de Roles de Agentes
*   **Claude (Web):** Agente Arquitecto y Redactor de Especificaciones (Outcome, Reglas, Criterios de Aceptación).
*   **Copilot (VS Code):** Agente de Implementación de Estructuras (Esquema de Base de Datos).
*   **OpenCode (Terminal):** Agente de Implementación Local (Lógica de Negocio y Algoritmos).
*   **DeepSeek (Web):** Agente de Respaldo y Consulta de Debugging.
*   **GitHub Copilot Cloud:** Agente Asíncrono de Pull Requests (asignación vía Issues).
*   **Humano (Director):** Toma de decisiones, revisión de código, configuración del entorno y aprobación final.

---

## Registro Cronológico de Interacciones

### Fase 0: Configuración del Entorno y Repositorio (Humano)
*   **Agente:** Humano (Director)
    *   **Tarea:** Configuración de WSL, VS Code, creación de la estructura de carpetas del proyecto (docs, tests, static, mcp_server) e inicialización del repositorio Git local. Conexión y subida a GitHub.
    *   **Evidencia:** Commits iniciales `[HUMANO]` (Estructura inicial y configuración de Git). Repositorio remoto creado.

### Fase 1: Definición de Arquitectura y Datos
*   **Agente:** Claude (Web)
    *   **Tarea:** Redacción del Problema/Outcome, Integraciones y análisis de riesgos de seguridad con roles y MCP. Generación del diseño de arquitectura (Web + SQLite + MCP).
    *   **Evidencia:** Documento `docs/specs/outcome.md` y diagrama de arquitectura v1.0 aprobado.
    *   **Agente:** Claude (Web)
    *   **Tarea:** Redacción del modelo lógico de datos (Entidades y Relaciones).
    *   **Evidencia:** Documento `docs/modelo-de-datos.md`.
*   **Agente:** Copilot (VS Code)
    *   **Tarea:** Lectura del modelo lógico de datos y generación del script de creación de base de datos SQLite.
    *   **Evidencia:** Archivo `db.py` implementado. Ejecución exitosa generó `taxicuentas.db` con las 7 tablas requeridas.
    *   **Commit:** `[COPILOT] Implementación del esquema de base de datos SQLite (db.py)`.

### Fase 2: Estructuración de la Lógica y Criterios de Aceptación
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Generación de la estructura inicial de funciones en el módulo principal.
    *   **Evidencia:** Archivo `flota.py` con las 6 firmas de funciones, importación de `db.py` y docstrings técnicos.
    *   **Commit:** `[OPENCODE] Estructura inicial de flota.py con firmas de funciones`.
*   **Agente:** Claude (Web)
    *   **Tarea:** Redacción de los Criterios de Aceptación (AC01-AC14) basados en las funciones creadas.
    *   **Evidencia:** Documento `docs/specs/acceptance-criteria.md`.
    *   **Commit:** `[CLAUDE] Criterios de Aceptación técnicos (AC01-AC14)`.
    ### Fase 3: Implementación de Lógica y Pruebas Unitarias
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Implementación de las funciones `registrar_pago` (validación de permisos y monto) y `calcular_deuda` (cálculo de días laborables e historial de cuotas).
    *   **Evidencia:** Código implementado en `flota.py`.
    *   **Commit:** `[OPENCODE/COPILOT] Implementación de registrar_pago y calcular_deuda...`
*   **Agente:** Copilot (VS Code)
    *   **Tarea:** Generación de pruebas unitarias (AC01, AC02, AC04) usando SQLite en memoria.
    *   **Evidencia:** Archivo `tests/test_flota.py` con 4 tests pasando en verde.
    ### Fase 4: Reglas de Negocio - Domingo Libre y Paz y Salvo
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Implementación de la lógica para `esta_paz_y_salvo` (verificación de deuda semanal de L-S) y `solicitar_domingo` (validación de fecha dominical y manejo de duplicados con `IntegrityError`).
    *   **Evidencia:** Funciones implementadas en `flota.py`.
*   **Agente:** Copilot (VS Code)
    *   **Tarea:** Adición de pruebas unitarias para AC06, AC08 y AC09 (validación de paz y salvo, solicitud exitosa y fecha inválida).
    *   **Evidencia:** Archivo `tests/test_flota.py` actualizado con 7 pruebas en verde.
    *   **Commit:** `[OPENCODE/COPILOT] Implementación de validación Paz y Salvo y solicitud de domingo libre`
    
    ### Fase 5: Finalización de la Lógica de Negocio
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Implementación de `aprobar_domingo` (validación de permisos y paz y salvo) y `obtener_panel_calendario` (generación de estados semanales verde/rojo/libre por taxista).
    *   **Evidencia:** Código completo en `flota.py`.
*   **Agente:** Copilot (VS Code)
    *   **Tarea:** Reestructuración y adición de pruebas unitarias para AC06, AC08, AC09, AC11 y AC12. Organización del archivo de pruebas para seguir el orden numérico de los criterios.
    *   **Evidencia:** `tests/test_flota.py` con 9 pruebas ejecutadas y pasando en verde.
    *   **Commit:** `[OPENCODE/COPILOT] Implementación final de flota.py...`

    ### Fase 6: Integración con Agentes (MCP)
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Creación de un script MCP de solo lectura que extrae el esquema de la base de datos SQLite a un archivo JSON (`esquema_bd.json`).
    *   **Evidencia:** `mcp_server/server.py` y `mcp_server/esquema_bd.json` generados y ejecutados con éxito.
    *   **Commit:** `[OPENCODE] Implementación del servidor MCP de solo lectura`

  ### Fase 7: Interfaz Web y Calendario LED
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Creación del servidor HTTP nativo (`app.py`) y diseño de la interfaz web inicial (`static/index.html`) con panel de LEDs (verde/rojo) y botón de WhatsApp.
    *   **Evidencia:** Código de `app.py` y `index.html` generado.
    *   **Commit:** `[OPENCODE] Implementación de App Web completa...`

### Fase 8: Datos de Prueba y Limpieza del Repositorio
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** 
        1. Generación de script de población de datos (`poblar_demo.py`) para simular taxistas con deudas y al día.
        2. Limpieza del repositorio: creación del archivo `.gitignore` en la raíz, eliminación de archivos temporales y ejecución del `git push` final.
    *   **Evidencia:** Base de datos poblada exitosamente, `.gitignore` configurado y repositorio sincronizado con GitHub.
    *   **Commit:** `[OPENCODE] Implementación de App Web completa...`

### Fase 9: Delegación Asíncrona y Code Review (GitHub Copilot Cloud)
*   **Agente:** GitHub Copilot Cloud (Agente Asíncrono)
    *   **Tarea:** Implementación de la lectura y uso de `telefono_whatsapp` en el backend y frontend, a partir de un Issue creado en GitHub.
    *   **Evidencia:** Issue #1 creado y asignado. Pull Request generado automáticamente, revisado por el Director (Humano) y fusionado (Merged) en la rama `main`. Pasaron las 10 pruebas unitarias y el análisis CodeQL.
    *   **Commit:** Generado automáticamente por GitHub (`Merge pull request #2 from...`)

    ### Fase 10: Documentación Final de la API
*   **Agente:** Humano (Director)
    *   **Tarea:** Creación del documento `docs/specs/api.md` para definir el contrato del endpoint `/api/panel`, especificando los parámetros de entrada y la estructura de la respuesta JSON (incluyendo el nuevo campo `telefono_whatsapp`).
    *   **Evidencia:** Archivo `docs/specs/api.md` guardado en el repositorio.
    *   **Commit:** `[HUMANO] Creación de la Especificación de API para el endpoint del panel`

    ### Fase 11: Lógica Avanzada de Estados y Hora Tope
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Implementación de la regla de negocio del "Amarillo por Hora Tope". Modificación de `obtener_panel_calendario` para recibir la hora actual y pintar de amarillo si está dentro del plazo, rojo si ya venció, y gris si es futuro. Creación del endpoint `POST /api/login`.
    *   **Evidencia:** Lógica implementada en `flota.py` y `app.py`.
*   **Agente:** Copilot (VS Code)
    *   **Tarea:** Actualización y creación de pruebas unitarias para validar la lógica de colores y el login (13 tests en total).
    *   **Evidencia:** `tests/test_flota.py` con 13 pruebas pasando en verde.

### Fase 12: Autenticación y Roles (Frontend)
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Implementación de la pantalla de Login en `static/index.html`. Adaptación del panel según el rol del usuario (Super Admin, Dueño, Cobrador).
    *   **Evidencia:** Interfaz de login funcional y validación de roles en el frontend.

### Fase 13: Flujo de Pagos Interactivo y Modales
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** 
        1. Hacer que los LEDs rojos y amarillos sean clicables para registrar pagos (conectados al endpoint `POST /api/pagos`).
        2. Implementación de la lógica de distribución de pagos (pagar deuda total o día individual).
        3. Creación de un sistema de Modales personalizados con CSS/JS (`#modal-overlay`) para reemplazar los `alert()` y `confirm()` nativos del navegador, manteniendo la estética del panel.
    *   **Evidencia:** `static/index.html` actualizado, `app.py` y `flota.py` con validación de pagos. 13 tests pasando y prueba E2E exitosa.

    ### Fase 14: Actualización de Documentación Base
*   **Agente:** Humano (Director)
    *   **Tarea:** Actualización de `business-rules.md`, `api.md` y `acceptance-criteria.md` para reflejar las nuevas reglas de negocio implementadas (Hora Tope, Roles, Flujo de Pagos, Modales).
    *   **Evidencia:** Specs sincronizadas con el código real.

    ### Fase 15: Backend del Panel de Super Admin
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Creación de `obtener_lista_duenos` en `flota.py` (cálculo de taxistas y deuda total por flota) y endpoint `GET /api/duenos` en `app.py`.
    *   **Evidencia:** Funciones implementadas y verificadas con 13 tests y prueba E2E.

    ### Fase 16: Expansión del Backend y Seguridad (Fase 2)
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Implementación de un sistema completo de seguridad y gestión de usuarios (Auth con Token Bearer, PBKDF2, invitaciones, recuperación de cuentas, bloqueo de usuarios y soporte por WhatsApp). Base de datos demo repoblada con roles de prueba.
    *   **Evidencia:** 20 tests pasando, `node --check` OK, y prueba E2E exitosa. Servidor corriendo en el puerto 8000.
*   **Nota del Director:** Se expandió el alcance del Issue #2 para incluir la seguridad y gestión de identidades, requisito fundamental para la versión final.

### Fase 17: Configuración del Dueño y Resiliencia Multiagente
*   **Agente:** OpenCode (Terminal)
    *   **Tarea:** Implementación inicial de las funciones `cambiar_tarifa` y `cambiar_hora_tope` en `flota.py`, y los endpoints en `app.py`. (Interrumpido por falta de tokens).
*   **Agente:** GitHub Copilot (VS Code)
    *   **Tarea:** Lectura del código de OpenCode. Detección de que el botón de configuración en el frontend estaba huérfano (sin lógica). Implementación del modal de configuración, conexión con los endpoints y dinamización de la `CUOTA_DIARIA` en `static/index.html`. Validación de sintaxis.
    *   **Evidencia:** 20 pruebas unitarias pasando en verde. Interfaz funcional. Este hito demuestra la resiliencia del flujo multiagente al poder relevar tareas entre agentes.
    *   **Commit:** `[COPILOT] Finalización de Configuración del Dueño...`

    ### Fase 18: Delegación Asíncrona - Eliminación de Taxista (GitHub Copilot Cloud)
*   **Agente:** GitHub Copilot Cloud (Agente Asíncrono)
    *   **Tarea:** Implementación de la desactivación lógica de taxistas (Issue asignado en GitHub) y generación de enlace de WhatsApp. 
    *   **Evidencia:** Pull Request revisado y fusionado. 24 pruebas unitarias pasando en verde. Análisis de CodeQL exitoso.
    *   **Commit:** Merge automático de GitHub.

    ### Fase 19: Lógica de Abonos y Aprobación del Dueño
*   **Agente:** GitHub Copilot (VS Code)
    *   **Tarea:** Implementación de la lógica de Solicitudes de Abono en `flota.py` (`solicitar_abono`, `aprobar_abono`, `rechazar_abono`). Creación de los endpoints correspondientes en `app.py` y adición de 3 pruebas unitarias en `tests/test_flota.py`.
    *   **Evidencia:** 23 pruebas unitarias pasando en verde. Diseño atómico de aprobación de pagos y cálculo de deuda pendiente.
    *   **Commit:** `[COPILOT] Implementación de Solicitudes de Abono (Backend y Pruebas)`

    ### Fase 20: Flujo de Abonos y Aprobaciones
*   **Agente:** GitHub Copilot (VS Code)
    *   **Tarea:** Implementación del frontend y backend para el flujo de abonos. El Cobrador solicita abonos (que requieren aprobación del dueño) y el Dueño puede aprobar o rechazar. Se creó el endpoint `GET /api/abonos/pendientes`, botones de "Abonar a cuenta" y "Cobrar Deuda Total", y se ajustó la lógica para evitar pagos parciales no autorizados.
    *   **Evidencia:** 25 pruebas unitarias pasando en verde. Flujo de cobros validado con roles.
    *   **Commit:** `[COPILOT] Implementación completa de Abonos y Corrección de Reglas de Cobro`

    ### Fase 21: Registro Robusto y Perfil del Taxista
*   **Agente:** GitHub Copilot (VS Code)
    *   **Tarea:** Implementación de validaciones de la normativa ATTT (cédula panameña, formato de placa T-XXXX, cupo 8T-XXXX, año y tipo de licencia). Creación del modal de "Perfil del Taxista" para consultar datos legales, mejora del formulario con UX de teléfono (+507) y actualización del endpoint del panel para incluir todos los campos.
    *   **Evidencia:** 25 pruebas unitarias pasando en verde. Dos flotas pobladas (Panamá y Colón) con 20 taxistas. Formulario funcional con validaciones en tiempo real.
    *   **Commit:** `[COPILOT] Fase 4: Registro robusto de taxistas (ATTT), Perfil Legal y UX de Teléfono`

    ### Fase 22: Onboarding, Exoneraciones y Gestión Avanzada (Fase 5)
*   **Agente:** OpenCode (Terminal) - *Relevo por agotamiento de créditos de Copilot.*
    *   **Tarea:** Implementación de las mejoras finales del sistema:
        1. **Onboarding:** Modal de configuración inicial tras el registro (Tarifa, Hora Tope, WhatsApp).
        2. **Normalización:** Placas y cupos en MAYÚSCULAS automáticas.
        3. **Lógica de Acuerdos:** Registro tardío con exoneración automática para el día de hoy.
        4. **Visualización:** Diferenciación de LEDs (Gris oscuro = futuro, Gris rayado = exonerado, Gris azulado = acuerdo de ingreso).
        5. **Administración:** Panel de taxistas bloqueados, eliminación permanente de taxistas y eliminación de flota (exclusivo del Super Admin).
    *   **Evidencia:** 34 pruebas unitarias pasando en verde. Sistema completo, robusto y con jerarquía de roles.
    *   **Commit:** `[OPENCODE] Fase 5: Onboarding, Exoneraciones, Bloqueos y Gestión Avanzada (34 tests)`

    ### Fase 23: Despliegue en Render y Tiempo Real (SSE)
*   **Agente:** OpenCode (Terminal) / Humano (Director)
    *   **Tarea:** Implementación de Server-Sent Events (SSE) para actualizaciones en tiempo real, notificaciones visuales (toasts), auto-inicialización de la base de datos para Render y despliegue exitoso en la nube.
    *   **Evidencia:** Aplicación desplegada en `https://taxicuents.onrender.com`. El panel se actualiza automáticamente cuando hay cambios en otra pestaña. 34 pruebas unitarias pasando en verde.
    *   **Commit:** `[OPENCODE] Fase 6: SSE Real, Toasts y Auto-inicialización de BD para Render`