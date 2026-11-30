"""
Automatische Programm-Updates.

Beim Start schaut die App unter der Adresse in `update_quelle.txt` nach einer neueren Version
(Datei version.json). Gibt es eine, werden die geänderten Dateien geladen, per Prüfsumme
kontrolliert und ersetzt. Ohne Internet oder ohne update_quelle.txt passiert einfach nichts.

Für Claude: `python updater.py --version-schreiben` erzeugt die version.json für ein neues Release.
"""
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ORDNER = os.path.dirname(os.path.abspath(__file__))
QUELLE = os.path.join(ORDNER, "update_quelle.txt")
VERSION = os.path.join(ORDNER, "version.json")
LOG = os.path.join(ORDNER, "berichte", "update_log.txt")
DATEIEN = ["README.md", "aktien_check.pyw", "analyse.py", "app.py", "icon.ico", "icon.png", "installieren.py",
           "installieren_mac.command", "installieren_windows.bat", "passwort_setzen.py", "requirements.txt",
           "start_mac.command", "start_windows.bat", "tagesupdate.py", "updater.py", "update_quelle.txt",
           ".streamlit/config.toml"]


def sha(pfad):
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def log(text):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} {text}\n")


def laden(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "Aktien-Check-Updater", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def version_schreiben():
    v = dt.datetime.now().strftime("%Y.%m.%d.%H%M")
    daten = {"version": v, "dateien": {f: sha(os.path.join(ORDNER, f)) for f in DATEIEN if os.path.exists(os.path.join(ORDNER, f))}}
    with open(VERSION, "w", encoding="utf-8") as f:
        json.dump(daten, f, indent=1)
    return v


def lokale_version():
    try:
        with open(VERSION, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"version": "0", "dateien": {}}


def pruefen_und_aktualisieren():
    """Gibt die neue Versionsnummer zurück, wenn aktualisiert wurde, sonst None. Wirft nie Fehler."""
    try:
        if not os.path.exists(QUELLE):
            return None
        basis = open(QUELLE, encoding="utf-8").read().strip().rstrip("/")
        if not basis.startswith("https://"):
            return None
        neu = json.loads(laden(f"{basis}/version.json"))
        alt = lokale_version()
        if neu.get("version", "0") <= alt.get("version", "0"):
            return None
        geaendert = [f for f, h in neu["dateien"].items()
                     if f in DATEIEN and (not os.path.exists(os.path.join(ORDNER, f)) or sha(os.path.join(ORDNER, f)) != h)]
        tmp = tempfile.mkdtemp(prefix="aktien_update_")
        for f in geaendert:  # erst alles laden und prüfen, dann ersetzen
            inhalt = laden(f"{basis}/{f}", timeout=30)
            if hashlib.sha256(inhalt).hexdigest() != neu["dateien"][f]:
                log(f"Prüfsumme falsch bei {f}, Update abgebrochen")
                shutil.rmtree(tmp, ignore_errors=True)
                return None
            ziel = os.path.join(tmp, f)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            with open(ziel, "wb") as fh:
                fh.write(inhalt)
        for f in geaendert:
            ziel = os.path.join(ORDNER, f)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            shutil.copyfile(os.path.join(tmp, f), ziel)
        shutil.rmtree(tmp, ignore_errors=True)
        with open(VERSION, "w", encoding="utf-8") as fh:
            json.dump(neu, fh, indent=1)
        if "requirements.txt" in geaendert:
            py = sys.executable.replace("pythonw", "python")
            subprocess.call([py, "-m", "pip", "install", "-q", "-r", os.path.join(ORDNER, "requirements.txt")],
                            creationflags=0x08000000 if os.name == "nt" else 0)
        log(f"Aktualisiert auf {neu['version']}: {', '.join(geaendert) or 'nur Versionsnummer'}")
        return neu["version"]
    except Exception as e:
        log(f"Kein Update ({type(e).__name__}: {e})")
        return None


if __name__ == "__main__":
    if "--version-schreiben" in sys.argv:
        print("Version", version_schreiben())
    else:
        print(pruefen_und_aktualisieren() or "Kein Update")
