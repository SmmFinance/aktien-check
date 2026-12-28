# Analyse-Tool für Aktien und ETFs (v0.1)

## Als App auf dem PC (einmal einrichten)
1. Python 3 installieren (python.org). Unter Windows beim Installieren den Haken bei „Add Python to PATH“ setzen.
2. Doppelklick auf `installieren_windows.bat` (Windows) bzw. `installieren_mac.command` (Mac).
   Das installiert alles und legt das Symbol **Aktien-Check** auf den Desktop.
3. Ab jetzt: Doppelklick auf **Aktien-Check**. Die App öffnet sich in einem eigenen Fenster.
   Beim allerersten Start legst du dort dein Passwort fest. Fenster schließen beendet die App.

Klappt der Start nicht, steht der Grund in `berichte/app_log.txt`.

### Passwort
- Ändern: `python passwort_setzen.py` ausführen und die App neu starten.
- Gespeichert wird nur eine unumkehrbare Prüfsumme (Hash) in `.streamlit/secrets.toml`, nicht das Passwort selbst. Die Datei nicht weitergeben.
- Passwort vergessen: `.streamlit/secrets.toml` löschen, beim nächsten Start fragt die App nach einem neuen.
- Die App ist nur auf deinem eigenen Rechner erreichbar (localhost), nicht von anderen Geräten im WLAN.

## Die Seiten der App
- **Entdecken**: Favoriten des Tages, neue Signale an der 200-Tage-Linie (Merkliste und Depot), Rangliste und deine Merkliste.
- **Analyse**: Suche nach Name, WKN, ISIN oder Ticker, dann Urteil, Notenverlauf der letzten Wochen, Kennzahlen, Kursverlauf, Vergleich mit einem Index, Sparplan-Rückblick und andere Aktien aus derselben Branche.
- **Vergleich**: 2 bis 4 Aktien oder ETFs nebeneinander (Note, Kennzahlen, Kursverlauf), bei zwei ETFs dazu die Überschneidung (Top 10 und Branchen).
- **Musterdepot**: Spielgeld-Depot mit echten Schlusskursen, rückwirkenden Käufen, Sparplänen und Dividenden, Depot-Check (Klumpenrisiko, 200-Tage-Linie), Rendite pro Jahr, Dividenden-Übersicht und CSV-Export. Gespeichert in `berichte/musterdepot.json`. Oben umschaltbar auf **Echtes Depot**: CSV der Bank (Depotübersicht oder Umsatzliste) einlesen, gespeichert in `berichte/echtes_depot.json`.
- **Termine & Bericht**: Quartalszahlen und Dividendentermine für Merkliste und Depot, dazu der Wochenbericht zum Herunterladen.
- **Labor**: zwei Strategien seit 2004 vergleichen, auch als Sparplan, dazu ein Sparrechner.
- **Hebelchinese**: zeigt, was ein Hebel (1× bis 10×) aus einem Wert gemacht hätte, mit Zinsen, Kosten und Reset, wie oft sich ein Kauf über 1, 3 oder 5 Jahre gelohnt hätte, dazu ein Knock-out-Rechner für echte Scheine.
- **ETF-Hamster** und **So funktioniert's**.
- **Design**: Knopf oben rechts, fünf Farbdesigns. Die Wahl steht in `berichte/einstellungen.json`.

## Über Claude oder per Kommandozeile
Schreib im Projekt einfach z.B. **„Analysiere SAP“** oder **„Hamster-Check“**.
Claude führt dann das Skript aus, sucht die aktuelle Nachrichtenlage (Politik, Zinsen, China, Russland)
und gibt dir den Bericht mit einer verständlichen Begründung. Das Tool läuft nur auf Abruf.

Selbst ausführen geht auch (Python 3 und `pip install yfinance pandas numpy`):

    python analyse.py SAP.DE --frei 1000
    python analyse.py "Rheinmetall" --news -1
    python analyse.py EXS3.DE
    python analyse.py hamster

## Wie das Ergebnis entsteht
**Note (0–100) = nur die Kennzahlen.**
Bei Aktien: Wachstum 30 %, Bewertung 25 % (KGV, PEG, EV/EBITDA, Free-Cashflow-Rendite), Kurstrend 20 %,
Profitabilität 15 %, Bilanz 5 %, Analysten 5 %.
Bei klassischen ETFs (MSCI World, S&P 500, DAX …): Rendite 35 %, Risiko 30 %, Kurstrend 20 %, Fondsgröße 15 %.
Bei Themen-ETFs (Schwellenländer, Branchen, Nasdaq, Nebenwerte …): Kurstrend 55 %, Rendite 20 %, Risiko 17 %, Fondsgröße 8 %.

- ab 65: **Kaufkandidat** · 50 bis 64: **Beobachten** · unter 50: **Finger weg**

**Markt-Ampel = das Umfeld, entscheidet über das Timing.**
US-Zinsen, Angstbarometer VIX, Trend des Heimatmarkts, Ölpreis, dazu Abzüge für Handelskonflikt
mit China, Russland/Energie und Zinsempfindlichkeit je nach Branche und Land.
Mit `--news -2 … +2` fließt Claudes Einschätzung der aktuellen Nachrichten zur Hälfte ein.

- Grün (ab 60): Umfeld unterstützt · Gelb (40–59): mit Limit kaufen · Rot (unter 40): eher warten

**200-Tage-Linie = Trendfilter.**
Schlusskurs über dem Durchschnitt der letzten 200 Schlusskurse: Kaufsignal. Darunter: nicht kaufen,
bei Bestand Verkaufssignal. Ein Kaufkandidat unter der Linie wird zu **Warten auf Trend**.
Kreuzt der Kurs die Linie oft, warnt das Tool und empfiehlt, nur freitags zu prüfen.

## Geld
- Mindestens 500 € pro Einzelposition. Mit `--frei <Betrag>` prüft das Tool, ob dein verfügbares Geld reicht.
- Der ETF-Hamster läuft getrennt: `hamster` sagt, was gerade dran ist und wann gewechselt wird.

Alle Schwellen stehen oben in `analyse.py` und lassen sich ändern.

Daten: Yahoo Finance (kostenlos, teils lückenhaft). Keine Anlage- oder Steuerberatung.
