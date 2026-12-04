import json
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.normpath(os.path.join(BASE_DIR, "..", "taxicuentas.db"))
OUTPUT_PATH = os.path.join(BASE_DIR, "esquema_bd.json")


def obtener_esquema():
    """Lee el esquema de todas las tablas sin modificar la base de datos."""
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        filas = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table'"
        ).fetchall()
    finally:
        conn.close()

    return {nombre: definicion for nombre, definicion in filas}


def main():
    esquema = obtener_esquema()

    with open(OUTPUT_PATH, "w", encoding="utf-8") as archivo:
        json.dump(esquema, archivo, ensure_ascii=False, indent=2)

    print(f"Archivo JSON generado correctamente: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
