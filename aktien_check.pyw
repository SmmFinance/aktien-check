"""
Aktien- & ETF-Check als Desktop-App.

Startet die Analyse im Hintergrund und öffnet sie in einem eigenen App-Fenster
(ohne Adressleiste, ohne Browser-Tabs). Fenster schließen = App beenden.

Wird von der Desktop-Verknüpfung gestartet (siehe installieren.py).
Die Endung .pyw sorgt unter Windows dafür, dass kein schwarzes Konsolenfenster aufgeht.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser

ORDNER = os.path.dirname(os.path.abspath(__file__))
TITEL = "Aktien- & ETF-Check"
LOG = os.path.join(ORDNER, "berichte", "app_log.txt")


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def server_starten(port):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    log = open(LOG, "w", encoding="utf-8")
    befehl = [sys.executable.replace("pythonw", "python"), "-m", "streamlit", "run", os.path.join(ORDNER, "app.py"),
              "--server.headless", "true", "--server.address", "127.0.0.1", "--server.port", str(port),
              "--browser.gatherUsageStats", "false"]
    extra = {}
    if os.name == "nt":
        extra["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    return subprocess.Popen(befehl, cwd=ORDNER, stdout=log, stderr=log, **extra)


def screener_im_hintergrund():
    """Einmal am Tag die Vorschläge neu berechnen, während die App schon benutzbar ist."""
    import datetime as dt
    heute = os.path.join(ORDNER, "berichte", f"screener_{dt.date.today():%Y-%m-%d}.json")
    marker = os.path.join(ORDNER, "berichte", ".screener_laeuft")
    if os.path.exists(heute):
        return None
    if os.path.exists(marker) and time.time() - os.path.getmtime(marker) < 1800:
        return None  # läuft schon in einem anderen Fenster
    open(marker, "w").close()
    extra = {"creationflags": 0x08000000} if os.name == "nt" else {}
    skript = f"import os,runpy,sys; sys.argv=['analyse.py','screener']\ntry:\n runpy.run_path('analyse.py', run_name='__main__')\nfinally:\n os.remove({marker!r})"
    return subprocess.Popen([sys.executable.replace("pythonw", "python"), "-c", skript], cwd=ORDNER,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)


def warten_bis_bereit(url, proc, sekunden=90):
    ende = time.time() + sekunden
    while time.time() < ende:
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(url + "/_stcore/health", timeout=2)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def app_browser():
    """Edge oder Chrome im App-Modus (eigenes Fenster ohne Adressleiste)."""
    kandidaten = []
    if os.name == "nt":
        for basis in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", "")):
            kandidaten += [os.path.join(basis, "Microsoft", "Edge", "Application", "msedge.exe"),
                           os.path.join(basis, "Google", "Chrome", "Application", "chrome.exe")]
    elif sys.platform == "darwin":
        kandidaten += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                       "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    else:
        kandidaten += [shutil.which(x) or "" for x in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    return next((k for k in kandidaten if k and os.path.exists(k)), None)


def fenster_oeffnen(url, proc):
    # 1. Wahl: echtes Programmfenster mit pywebview
    try:
        import webview
        webview.create_window(TITEL, url, width=1400, height=900, min_size=(900, 600))
        webview.start()
        return
    except Exception:
        pass
    # 2. Wahl: Edge/Chrome im App-Modus, eigenes Profil, damit das Fenster beim Schließen wirklich endet
    browser = app_browser()
    if browser:
        profil = tempfile.mkdtemp(prefix="aktien_check_")
        fenster = subprocess.Popen([browser, f"--app={url}", f"--user-data-dir={profil}", "--window-size=1400,900",
                                    "--no-first-run", "--no-default-browser-check"])
        fenster.wait()
        shutil.rmtree(profil, ignore_errors=True)
        return
    # 3. Notlösung: normaler Browser-Tab, Server läuft, bis die Konsole/der Prozess beendet wird
    webbrowser.open(url)
    proc.wait()


def fehler(text):
    try:
        import tkinter
        from tkinter import messagebox
        r = tkinter.Tk()
        r.withdraw()
        messagebox.showerror(TITEL, text)
    except Exception:
        print(text)


if __name__ == "__main__":
    # 1. Programm-Updates holen (dauert nur Sekunden, ohne Internet wird es übersprungen)
    if "--nach-update" not in sys.argv:
        try:
            sys.path.insert(0, ORDNER)
            import updater
            if updater.pruefen_und_aktualisieren():
                # mit dem neuen Programm noch einmal starten
                os.execv(sys.executable, [sys.executable, os.path.abspath(__file__), "--nach-update"])
        except Exception:
            pass
    port = freier_port()
    url = f"http://127.0.0.1:{port}"
    proc = server_starten(port)
    screener_im_hintergrund()  # läuft weiter, auch wenn das Fenster zu ist, bis er fertig ist
    try:
        if not warten_bis_bereit(url, proc):
            fehler(f"Die App konnte nicht starten. Details stehen in:\n{LOG}\n\n"
                   "Meist fehlt ein Paket. Dann bitte installieren.py noch einmal ausführen.")
        else:
            fenster_oeffnen(url, proc)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
