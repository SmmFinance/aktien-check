@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "installieren.py" (
  echo Bitte die Zip-Datei zuerst entpacken: Rechtsklick auf Aktien-Check.zip, "Alle extrahieren".
  echo Dann im entpackten Ordner installieren_windows.bat starten.
  pause & exit /b
)
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
  echo Python wurde nicht gefunden. Bitte von python.org installieren und dabei "Add Python to PATH" anhaken.
  pause & exit /b
)
%PY% installieren.py
