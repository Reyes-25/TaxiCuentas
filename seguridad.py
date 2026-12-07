import hashlib
import hmac
import secrets

ITERACIONES = 120_000


def hashear_contrasena(contrasena):
    """Devuelve un hash PBKDF2 con sal para almacenar contraseñas."""
    if not isinstance(contrasena, str) or not contrasena:
        raise ValueError("La contraseña es obligatoria.")
    sal = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        contrasena.encode("utf-8"),
        bytes.fromhex(sal),
        ITERACIONES,
    ).hex()
    return f"pbkdf2_sha256${ITERACIONES}${sal}${digest}"


def verificar_contrasena(contrasena, almacenada):
    """Verifica una contraseña y mantiene compatibilidad con datos demo antiguos."""
    if not isinstance(contrasena, str) or not almacenada:
        return False

    if almacenada.startswith("pbkdf2_sha256$"):
        try:
            _, iteraciones, sal, digest = almacenada.split("$", 3)
            calculado = hashlib.pbkdf2_hmac(
                "sha256",
                contrasena.encode("utf-8"),
                bytes.fromhex(sal),
                int(iteraciones),
            ).hex()
        except (TypeError, ValueError):
            return False
        return hmac.compare_digest(calculado, digest)

    return hmac.compare_digest(contrasena, str(almacenada))


def generar_token():
    """Genera un token aleatorio apto para enlaces y sesiones."""
    return secrets.token_urlsafe(32)


def hash_token(token):
    """Guarda solo el hash de los tokens en la base de datos."""
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()
