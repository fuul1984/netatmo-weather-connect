# Netatmo Weather Connect v1.0.1

**GitHub-Titel:** Netatmo Weather Connect v1.0.1 – Stabilität, Scheduler und UDP-Daten

Diese Version verbessert die Zuverlässigkeit der Netatmo-Integration in Loxone.
Die Aktualitätsgrenze bleibt einstellbar und wird weiter pro Messwert geprüft.
Anstelle des pauschalen Fehlerwerts -9999 lassen sich Ersatzwerte im UDP-Reiter nach
Messwerttyp definieren. Bei Messwerten mit Zeitstempel werden keine künstlichen
Zeitangaben erzeugt. Der unabhängige Heartbeat wird minütlich über den Scheduler
verschickt und bewertet ausschliesslich Plugin-/API-Verfügbarkeit.

Weiterhin: sichere Erkennung alter Cron-Duplikate, regelmässiger erneuter Versand
unveränderter Werte im Änderungsmodus, Logrotation bei 2,5 MiB mit einer Sicherung,
Ansicht beider Logs und robuste Intervallsteuerung.

**Upgrade:** Bestehende Konfiguration, Tokens, UDP-Auswahl und Keys bleiben erhalten.
Der historische Standard LOG_MAX_KB=1024 wird auf 2560 migriert.
**Tag:** v1.0.1
**AutoUpdate:** release.cfg und prerelease.cfg verweisen auf v1.0.1; aktiv erst,
wenn der Quellstand inkl. Tag v1.0.1 im GitHub-Repository veröffentlicht ist.

## Prüfungen

- Automatisierte Simulation: API-Erfolg, ältere Messdaten, typabhängige Ersatzwerte, echte Werte nach Wiederherstellung, UDP-Auffrischung, Bool 1/0.
- Eigenständiger Scheduler-Heartbeat: 1 und 0 je Fehlerschwelle, Status und Protokoll.
- Logrotation mit maximal 2,5 MiB und genau einer Sicherung.
- Upgrade-Simulation mit Erhalt von OAuth-Datei, 5-Minuten-Abruf, 45-Minuten-Aktualitätsgrenze, Heartbeat-Schwelle 5 und UDP-Auswahl.
- Sichere Archivierung des doppelten `_837`-Cron-Eintrags, keine Entfernung der alten Installation.
- Python- und Shell-Syntax, Perl-CGI-Syntax mit lokalen Modul-Stubs, ZIP-Struktur.

**Noch erforderlich für die Veröffentlichung:** Testinstallation auf echtem LoxBerry und Bestätigung von Netatmo-OAuth, Loxone-UDP, AutoUpdate, Responsive-UI. GitHub-Tag und Release wurden nicht online veröffentlicht.
