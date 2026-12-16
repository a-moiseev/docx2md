"""Password hash for admin.json: python -m app.admin.passwd"""

import getpass
import secrets

from app.admin.auth import hash_password

if __name__ == "__main__":
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Again: "):
        raise SystemExit("Passwords do not match")
    if len(password) < 12:
        raise SystemExit("Password is shorter than 12 characters")
    print(hash_password(password))
    print(f"secret_key, if you have none yet: {secrets.token_hex(32)}")
