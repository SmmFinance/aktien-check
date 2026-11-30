"""
Legt das Passwort für die App fest (oder ändert es).
Start: python passwort_setzen.py   (die Start-Datei macht das beim ersten Mal automatisch)

Gespeichert wird nur ein Hash in .streamlit/secrets.toml, nicht das Passwort selbst.
"""
import getpass
import hashlib
import os
import secrets

ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".streamlit")
DATEI = os.path.join(ORDNER, "secrets.toml")


def hash_passwort(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()


def speichere(pw):
    salt = secrets.token_hex(16)
    os.makedirs(ORDNER, exist_ok=True)
    with open(DATEI, "w", encoding="utf-8") as f:
        f.write(f'passwort_salt = "{salt}"\npasswort_hash = "{hash_passwort(pw, salt)}"\n')


def lade():
    """Gibt (salt, hash) zurück oder None, wenn noch kein Passwort festgelegt ist."""
    if not os.path.exists(DATEI):
        return None
    import tomllib
    with open(DATEI, "rb") as f:
        d = tomllib.load(f)
    if "passwort_salt" in d and "passwort_hash" in d:
        return d["passwort_salt"], d["passwort_hash"]
    return None


if __name__ == "__main__":
    print("Neues Passwort für den Aktien- & ETF-Check festlegen.")
    while True:
        pw = getpass.getpass("Passwort (mind. 8 Zeichen, wird nicht angezeigt): ")
        if len(pw) < 8:
            print("Zu kurz, bitte mindestens 8 Zeichen.")
            continue
        if getpass.getpass("Nochmal zur Bestätigung: ") != pw:
            print("Die beiden Eingaben stimmen nicht überein. Nochmal.")
            continue
        break
    speichere(pw)
    print("Gespeichert. Ab jetzt fragt die App beim Öffnen nach diesem Passwort.")
