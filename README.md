# Netatmo Weather Connect für LoxBerry

Netatmo Weather Connect integriert Netatmo-Wetterstationen und deren Module in Loxone. Messwerte werden über die Netatmo-API abgerufen und ausgewählte Werte per UDP an einen in LoxBerry konfigurierten Miniserver übertragen.

**Version dieses Quellstands:** 1.1.0  
**Mindestversion:** LoxBerry 4.0.0  
**Maintainer:** Peter Steiner

## Funktionen

- Netatmo-Wetterstationen und Module dynamisch auslesen
- verfügbare Messwerte dynamisch erkennen und einzeln für UDP auswählen
- Temperatur, Feuchte, CO₂, Druck, Geräusch, Regen, Wind, Böen sowie weitere von der API gelieferte Werte verarbeiten
- stabile Loxone-kompatible UDP-Namen und `key=value`-Übertragung
- Boolean-Werte als `1/0`
- OAuth mit automatischer Access-Token-Erneuerung über den Refresh Token
- Heartbeat für Plugin-/API-Status
- getrennte Aktualitätsprüfung der Messwerte
- veraltete ausgewählte Messwerte mit konfigurierbaren typabhängigen Ersatzwerten übertragen
- konfigurierbare Heartbeat-Fehlerschwelle für temporäre API-Aussetzer
- Scheduler/Worker-Architektur mit Schutz gegen parallele Worker-Läufe
- deutsche responsive Weboberfläche
- LoxBerry AutoUpdate ohne GitHub Actions oder eigenen Build-Job

## Architektur

Der reguläre Hintergrundablauf ist bewusst einfach gehalten:

```text
LoxBerry Cron -> Scheduler -> Worker
```

- **CGI:** Oberfläche, Einstellungen, Status, UDP-Auswahl und manuelle Aktionen
- **Config:** persistente Plugin-Einstellungen
- **Auth:** OAuth-/Tokenverwaltung
- **Scheduler:** sendet den Heartbeat jede Minute und startet den Worker nur zum konfigurierten Abrufintervall
- **Worker:** API-Abruf, Datenverarbeitung, Aktualitätsprüfung und UDP-Versand
- **UDP:** Übertragung an Loxone
- **Logging:** zentrale Diagnose ohne Secrets

Es wird kein permanenter Daemon und kein UDP-Steuerlistener benötigt.

## UDP

Grundsätzlich werden Messwerte als `key=value` gesendet. Bestehende veröffentlichte Namen werden aus Kompatibilitätsgründen beibehalten.

Beispiele:

```text
Attikawohnung.Bedroom.Temperature=21.4
Attikawohnung.Bedroom.Humidity=48
Attikawohnung.Bedroom.CO2=734
Netatmo.Heartbeat=1
```

Die Oberfläche bestimmt, welche erkannten Werte übertragen werden. Im Modus „Nur Änderungen“ werden aktuelle unveränderte Werte nach Ablauf des Auffrischungsintervalls (Standard 10 Minuten) beim nächsten regulären Abruf erneut gesendet. Die UDP-Seite enthält konfigurierbare Ersatzwerte pro Messwerttyp für veraltete Messdaten.

## Heartbeat und Datenaktualität

Der Heartbeat bewertet ausschließlich den Zustand von Plugin und Netatmo-API:

```text
Netatmo.Heartbeat=1
Netatmo.Heartbeat=0
```

Kurze temporäre API-Aussetzer können über **Heartbeat – Fehler bis Störung** entprellt werden. Standard ist 3; empfohlen wird nicht unter 3. Ein erfolgreicher API-Lauf setzt den Fehlerzähler sofort zurück. Der Heartbeat wird jede Minute unabhängig vom Netatmo-API-Abruf gesendet und fällt auch bei zu lange ausbleibenden erfolgreichen API-Läufen auf `0`.

Die Aktualität der Messwerte wird unabhängig davon anhand der Netatmo-Zeitstempel bewertet. Ist ein ausgewählter Wert älter als die konfigurierte Grenze, wird ein je Messwerttyp konfigurierbarer numerischer Ersatzwert gesendet. Dadurch bedeutet ein erreichbarer API-Dienst nicht automatisch, dass alte Messwerte als aktuell gelten.

## OAuth und Sicherheit

Für den dauerhaften Betrieb wird eine Netatmo Developer App mit dem benötigten `read_station`-Zugriff verwendet. Access Token und Refresh Token werden sicher außerhalb des Webroots gespeichert. Access Tokens werden automatisch erneuert; ein von Netatmo rotierter Refresh Token wird ebenfalls gespeichert.

Tokens, Passwörter und Client Secrets werden nicht in das Plugin-Log geschrieben und in der Oberfläche nicht offen dargestellt. Die Netatmo-API wird ausschließlich über HTTPS mit TLS-Zertifikatsprüfung angesprochen.

## Installation

Das Plugin kann als ZIP über die LoxBerry Plugin-Verwaltung installiert werden. Ab Version 0.9.0 ist AutoUpdate aktiviert.

Repository: https://github.com/fuul1984/netatmo-weather-connect

## Updatesicherheit

Bei einem Upgrade bleiben insbesondere erhalten:

- Plugin-Konfiguration
- OAuth-/Token-Daten
- Miniserver- und UDP-Einstellungen
- UDP-Auswahl
- Abrufintervall
- Heartbeat-Einstellungen und Fehlerzustand
- erkannte UDP-Werte und relevanter Laufzeitstatus

Neue Konfigurationswerte werden mit Defaults ergänzt, ohne bestehende Werte zu überschreiben. Die konfigurierte Loggrenze bleibt unverändert (Standard bei Neuinstallation 2560 KiB pro Datei). Das Log rotiert mit genau einer Sicherung `.log.1`; diese kann über den Reiter Log eingesehen werden.

## AutoUpdate ohne GitHub-Job

`release.cfg` und `prerelease.cfg` liegen im `main`-Branch. Das eigentliche Installationsarchiv wird nicht durch eine GitHub Action gebaut. `ARCHIVEURL` verweist direkt auf das automatisch von GitHub bereitgestellte ZIP eines Git-Tags, zum Beispiel:

```text
https://github.com/fuul1984/netatmo-weather-connect/archive/refs/tags/v1.1.0.zip
```

Der Tag muss auf den fertigen Release-Commit zeigen. Die Release-Seite und das Tag-Archiv werden vor der Aktivierung der neuen AutoUpdate-Metadaten auf main geprüft.

## Herkunft und Lizenz

Das Projekt basiert auf dem veröffentlichten Netatmo-Weather-LoxBerry-Plugin von Michael Miklis und wurde für aktuelle LoxBerry-Versionen architektonisch und sicherheitstechnisch weiterentwickelt. Lizenz- und Herkunftshinweise befinden sich in `LICENSE.md`.


## Logging und Worker-Diagnose ab 1.1.0

Unter **Einstellungen → Log-Detailgrad** ist INFO (Normalbetrieb, Zusammenfassung pro Worker-Lauf) oder DEBUG (jedes empfangene Messwert-/UDP-Telegramm inklusive unverändertem Heartbeat) wählbar. Der Heartbeat wird weiterhin jede Minute gesendet; INFO zeigt nur die erstmalige Übertragung und Zustandsänderungen. Die UDP-Namen bleiben bestehen. Das Log behält eine Vorgängerdatei (.1); der vorhandene LOG_MAX_KB-Wert (Standard 2560 KiB pro Datei) bleibt beim Upgrade unverändert.

Der Minuten-Scheduler startet den kurzlebigen API-Worker unabhängig vom Heartbeat. Kernel-Dateisperren (flock) werden beim Prozessende automatisch freigegeben. Lock-Dateien bleiben als Inode bestehen und dürfen im laufenden Betrieb nicht gelöscht werden. Bestehende PID-Dateien werden nur dann als Sperre behandelt, wenn das zugehörige alte Skript tatsächlich noch läuft. Der Worker besitzt ein begrenztes Zeitbudget; ein externer Timeout schützt zusätzlich vor blockierendem I/O.

Der Worker beendet einen normalen Lauf deutlich vor dem Zeitlimit. Ist der Abruf blockiert, greift ein internes Zeitlimit nach 170 Sekunden und zusätzlich ein externer Timeout nach 180 Sekunden (mit fünf Sekunden Frist für die Zwangsbeendigung). Nach dem Prozessende ist die Kernel-Sperre frei. Der Scheduler wartet nicht auf den Worker und kann den Heartbeat weiter senden.
