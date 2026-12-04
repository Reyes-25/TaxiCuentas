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