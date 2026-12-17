# Netatmo Weather Connect 1.1.0 – Wiki-Ergänzung

## Neu in Version 1.1.0

- Kernel-Sperren (flock) schützen zuverlässig vor parallelen Worker-Läufen. Verwaiste PID-Dateien führen nicht mehr zu dauerhaften Blockierungen.
- Der Minuten-Scheduler startet den API-Worker unabhängig vom Heartbeat. Die API-Abrufintervalle und die bisherigen Heartbeat-Einstellungen bleiben unverändert.
- Ein begrenztes Worker-Zeitbudget (interner Abbruch nach 170 Sekunden, externer Timeout nach 180 Sekunden plus fünf Sekunden Frist) schützt vor länger blockierenden Abrufen.
- Unter **Einstellungen → Log-Detailgrad** stehen INFO und DEBUG zur Wahl.
- Gemeinsame, prozesssichere Logrotation mit einer Vorgängerdatei (Standard 2560 KiB pro Datei, vorhandene Grenzen bleiben bestehen).
- Auf der Statusseite sind der letzte Worker-Start und seine Laufzeit sichtbar.

### Logging
INFO eignet sich für den Dauerbetrieb. Pro Worker-Lauf werden API-Ergebnis, Geräte-/Modulanzahl, erkannte, ausgewählte, aktuelle bzw. veraltete Werte, UDP-Anzahl und Laufzeit protokolliert. Der Heartbeat wird weiterhin minütlich versendet, aber im INFO-Log nur bei Erstversand oder Zustandswechsel erfasst. DEBUG ergänzt Einzelwerte und jedes UDP-Telegramm.

### Update
LoxBerry ab 4.0.0. Keine Änderungen an den bestehenden UDP-Namen, OAuth-Daten, UDP-Auswahl, Ersatzwerten oder Intervallen. Ein laufender alter Worker wird nicht gewaltsam übernommen. Lock-Dateien dürfen im laufenden Betrieb nicht gelöscht werden.

Repository: https://github.com/fuul1984/netatmo-weather-connect

Release: https://github.com/fuul1984/netatmo-weather-connect/releases/tag/v1.1.0
