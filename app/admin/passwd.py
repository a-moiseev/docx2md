"""Password hash for admin.json: python -m app.admin.passwd"""

import getpass
import secrets

from app.admin.auth import hash_password

if __name__ == "__main__":
    password = getpass.getpass("Пароль: ")
    if password != getpass.getpass("Ещё раз: "):
        raise SystemExit("Пароли не совпадают")
    if len(password) < 12:
        raise SystemExit("Пароль короче 12 символов")
    print(hash_password(password))
    print(f"secret_key, если ещё нет: {secrets.token_hex(32)}")
