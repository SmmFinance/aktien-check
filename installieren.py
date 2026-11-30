"""
Einmalige Installation des Aktien- & ETF-Checks als Desktop-App.

- installiert die nötigen Python-Pakete
- legt eine Verknüpfung „Aktien-Check“ mit Symbol auf den Desktop
  (Windows: Verknüpfung, Mac: kleine .app)

Danach startest du die App per Doppelklick auf das Desktop-Symbol.
"""
import os
import subprocess
import sys

ORDNER = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(ORDNER, "aktien_check.pyw")
NAME = "Aktien-Check"


def pakete():
    print("Installiere Pakete (das dauert beim ersten Mal 1 bis 3 Minuten) ...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--upgrade", "-r", os.path.join(ORDNER, "requirements.txt")])
    try:
        # eigenes Programmfenster; wenn das nicht klappt, nutzt die App Edge/Chrome im App-Modus
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "pywebview"])
    except Exception:
        print("Hinweis: pywebview ließ sich nicht installieren. Die App öffnet sich dann in einem Edge/Chrome-App-Fenster.")


def windows():
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        pythonw = sys.executable
    ps = f"""
$d = [Environment]::GetFolderPath('Desktop')
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d '{NAME}.lnk'))
$s.TargetPath = '{pythonw}'
$s.Arguments = '"{STARTER}"'
$s.WorkingDirectory = '{ORDNER}'
$s.IconLocation = '{os.path.join(ORDNER, "icon.ico")}'
$s.Description = 'Aktien- und ETF-Analyse'
$s.Save()
"""
    subprocess.check_call(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps])
    print(f"Verknüpfung „{NAME}“ liegt auf dem Desktop.")


def mac():
    app = os.path.expanduser(f"~/Desktop/{NAME}.app")
    macos = os.path.join(app, "Contents", "MacOS")
    res = os.path.join(app, "Contents", "Resources")
    os.makedirs(macos, exist_ok=True)
    os.makedirs(res, exist_ok=True)
    skript = os.path.join(macos, NAME)
    with open(skript, "w") as f:
        f.write(f'#!/bin/bash\ncd "{ORDNER}"\nexec "{sys.executable}" "{STARTER}"\n')
    os.chmod(skript, 0o755)
    icon = ""
    try:  # Symbol erzeugen, wenn macOS-Werkzeuge vorhanden sind
        iconset = os.path.join(res, "icon.iconset")
        os.makedirs(iconset, exist_ok=True)
        for g in (16, 32, 128, 256, 512):
            subprocess.check_call(["sips", "-z", str(g), str(g), os.path.join(ORDNER, "icon.png"),
                                   "--out", os.path.join(iconset, f"icon_{g}x{g}.png")], stdout=subprocess.DEVNULL)
        subprocess.check_call(["iconutil", "-c", "icns", iconset, "-o", os.path.join(res, "icon.icns")])
        icon = "<key>CFBundleIconFile</key><string>icon</string>"
    except Exception:
        pass
    with open(os.path.join(app, "Contents", "Info.plist"), "w") as f:
        f.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>{NAME}</string>
<key>CFBundleExecutable</key><string>{NAME}</string>
<key>CFBundleIdentifier</key><string>local.aktien-check</string>
<key>CFBundlePackageType</key><string>APPL</string>
{icon}
</dict></plist>
""")
    print(f"App „{NAME}“ liegt auf dem Schreibtisch. Beim ersten Öffnen: Rechtsklick > Öffnen (macOS fragt einmal nach).")


if __name__ == "__main__":
    try:
        pakete()
        if os.name == "nt":
            windows()
        elif sys.platform == "darwin":
            mac()
        else:
            print(f"Starten mit: {sys.executable} {STARTER}")
        print("\nFertig. Doppelklick auf das Symbol startet die App.")
    except Exception as e:
        print(f"\nFehler: {e}\nBitte den Text oben an Claude schicken.")
    if os.name == "nt":
        input("\nEnter drücken zum Schließen ...")
