# Changelog

## 1.2.0 – Security, OAuth und Update-Stabilität (2026-12-18)

Sicherheitsrelease auf Basis des praxiserprobten internen Teststands 1.1.2.
Vielen Dank an DiabloVmax1200 für den ausführlichen Security- und Code-Review in GitHub Issue #2.

### Wichtige Änderung
- Der Legacy-Login mit Netatmo-Kontopasswort und Web-Session wurde entfernt. Von nun an wird ausschliesslich OAuth unterstützt. Vor einem Update von einer Legacy-only-Installation OAuth einrichten und prüfen; bestehende OAuth-Installationen müssen nicht neu angemeldet werden.
- Historische Kontozugangsdaten und Web-Session-Dateien werden bei der Migration aus dem Plugin entfernt. Externe Backups bleiben unverändert.

### Sicherheit und Robustheit
- UDP-Schlüssel und -Werte streng validiert: ausschliesslich endliche numerische Werte, Boolean als 1/0, ungültige oder kollisionsgefährdete Schlüssel werden verworfen. Gültige veröffentlichte Namen, auch mit Umlauten, bleiben unverändert.
- Fehlerhafte einzelne Messwerte werden isoliert; bei bekannten veralteten Werten bleibt der konfigurierbare numerische Ersatzwert auch bei ungültigem Rohwert wirksam. Zeitstempel werden nicht künstlich ersetzt.
- Gemeinsame Dateisperre für Worker und UDP-Auswahl in der UI. Neue Werte werden ergänzt, bestehende Auswahlen nicht überschrieben.
- Private temporäre Dateien (0600), atomare Speicherung, kein Speichern der Konfiguration bei einem Fehler beim Speichern der OAuth-Daten. Schreibende CGI-Aktionen nur per POST mit CSRF-Prüfung.
- OAuth-Speicherung und Refresh verwenden eine gemeinsame Sperre. Die Upgrade-Skripte warten auf aktive Worker, schützen die Datensicherung und übernehmen keinen älteren Refresh Token anstelle eines neueren vorhandenen Tokens. Die zeitlich begrenzte Upgrade-Sperre wird nach Abschluss entfernt bzw. läuft bei einem Abbruch nach spätestens zehn Minuten ab.
- Netatmo-Anfragen nur über HTTPS mit Zertifikatsprüfung, ohne Weiterleitungen, mit begrenztem Antwortumfang (5 MiB).
- Absolute LoxBerry-Pfade ohne Rückfall auf das aktuelle Arbeitsverzeichnis; Heartbeat-Key und Konfigurationsverarbeitung abgesichert.
- Hinweise zur Begrenzung des UDP-Eingangs auf die LoxBerry-IP sowie zum Anonymisieren privater Stations-/Modulnamen in Logs.

### Kompatibilität und Veröffentlichung
- LoxBerry 4.0.0 oder neuer. Bestehende gültige UDP-Namen, OAuth-Daten, Miniserver, Auswahl, Intervalle, Heartbeat- und Ersatzwert-Einstellungen bleiben erhalten.
- AutoUpdate aktiviert; Stable- und Prerelease-Metadaten zeigen auf v1.2.0. Veröffentlichung aus dem fertigen Git-Tag.
- Praxistest des Teststands 1.1.2 am 18.12.2026: reguläre und manuelle Abrufe, automatische Erholung nach vorübergehenden HTTP-503-Fehlern und automatische OAuth-Token-Erneuerung erfolgreich.
- Programmcode des freigegebenen Teststands unverändert; nur Versions-/Release-Metadaten und Dokumentation angepasst.

## 1.1.0 – Worker-Stabilität und Logging

- Worker- und Scheduler-Sperren werden per Linux flock verwaltet. PID-Dateien aus 1.0.2 blockieren nur während eines tatsächlich noch laufenden alten Skripts; verwaiste oder wiederverwendete PIDs blockieren keine neuen Abrufe.
- Scheduler startet einen kurzlebigen Worker-Prozess, ohne auf den API-Abruf zu warten. Der Minuten-Heartbeat und das reguläre Abrufintervall bleiben erhalten.
- Worker-Zeitlimit: geordneter Abbruch nach 170 Sekunden, äußerer Timeout nach 180 Sekunden (bei Bedarf SIGKILL fünf Sekunden später). Abbruch-Erkennung und Diagnose im Status/Log.
- INFO: Worker-Start, API-Abruf, Ergebnis, Geräte/Module/Werte/UDP-Anzahl, Laufzeit, Heartbeat-Wechsel. DEBUG: einzelne Messwerte, UDP-Telegramme und unveränderte Heartbeats.
- Gemeinsame prozesssichere Rotation; der vorhandene Grenzwert pro Logdatei und eine Vorgängerdatei bleiben erhalten.
- Neue Einstellung Log-Detailgrad, Standard INFO; unveränderte UDP-Namen, Heartbeat-Schwelle, Ersatzwerte, OAuth- und Update-Konfiguration.
- Stable- und Prerelease-AutoUpdate verweisen auf den gemeinsamen Release-Tag v1.1.0.
- Programmcode unverändert gegenüber dem im Vorfeld getesteten internen Build 1.0.3.

## 1.0.2 – 29.11.2026

- Behebt das Zurücksetzen ausgewählter UDP-Werte mit Umlauten oder Sonderzeichen beim Speichern (z. B. `Büro`, `Außenmodule`).
- Unicode-UDP-Schlüssel bleiben unverändert in `udp_selection.json` und bei der Übertragung an Loxone.
- ASCII-sichere, aus UTF-8 kodierte Formularfeldnamen für die UDP-Auswahl; funktioniert unabhängig von der CGI-Zeichenkodierung.
- Fehlende oder ungültige Formulareingaben werden abgewiesen, ohne die zuvor gespeicherte UDP-Auswahl zu überschreiben.
- Alle Funktionen und persistenten Einstellungen von 1.0.1 bleiben unverändert.

## 1.0.1 – 31.10.2026

- Individuelle, numerische Ersatzwerte je Messwerttyp statt pauschal -9999; in UDP konfigurierbar.
- Zeitstempel werden bei Veraltung nicht künstlich ersetzt; digitale Erreichbarkeit immer 0.
- Heartbeat unabhängig von API-Worker-Lauf über den 1-Minuten-Scheduler, mit Fehlerschwelle.
- Robusterer 5-Minuten-Abruf trotz Sekundenversatz des Cron-Schedulers.
- Im Modus „Nur Änderungen“ gültige Werte spätestens nach 10 Minuten erneut senden.
- Logrotation mit 2,5 MiB pro Datei und genau einer Sicherung (.log.1); beide in der UI lesbar.
- Vorsichtige Bereinigung eindeutig erkannter alter `_NNN`-Cron-Duplikate.
- Keine Änderung bestehender UDP-Namen; OAuth und Konfig bleiben erhalten.

## 1.0.0 – Stable

- Erster stabiler Release von Netatmo Weather Connect.
- Keine funktionalen Änderungen gegenüber dem erfolgreich getesteten Stand 0.9.1.
- AutoUpdate 0.9.0 -> 0.9.1 über GitHub erfolgreich geprüft.
- Upgrade-Sicherheit für Konfiguration, OAuth-/Token-Daten, UDP-Auswahl, Intervalle und Heartbeat-Einstellungen praktisch geprüft.
- Scheduler/Worker, UDP-Versand und selbstständige Wiederaufnahme nach LoxBerry-Neustart erfolgreich geprüft.
- Temporäre Netatmo-API-Fehler werden mit konfigurierbarer Heartbeat-Fehlerschwelle behandelt; Datenaktualität bleibt davon getrennt.
- Stable- und Prerelease-Metadaten auf v1.0.0 aktualisiert.

## 0.9.1 – AutoUpdate-Test

- Keine funktionalen Änderungen gegenüber 0.9.0.
- Versions- und Release-Metadaten auf 0.9.1 aktualisiert.
- Dient ausschließlich zur Prüfung des realen LoxBerry-AutoUpdates von 0.9.0 auf 0.9.1 sowie des Erhalts der bestehenden Konfiguration.

## 0.9.0 – Release Candidate

Erster für die Veröffentlichung im Repository `fuul1984/netatmo-weather-connect` vorbereiteter Release Candidate.

### Stabilität
- stabiler Ablauf `LoxBerry Cron -> Scheduler -> Worker`
- Worker-Locking gegen parallele API-Abrufe
- Bereinigung alter bzw. doppelter Netatmo-Cron-Auslöser bei Installation und Upgrade
- saubere Behandlung von Netzwerkfehlern, Timeouts sowie temporären HTTP-429/5xx-Fehlern
- keine aggressiven Retry-Schleifen

### Netatmo / OAuth
- OAuth-/Refresh-Token-Verwaltung für dauerhaften unbeaufsichtigten Betrieb
- automatische Erneuerung des Access Tokens
- sichere Speicherung rotierter Refresh Tokens
- HTTPS mit TLS-Prüfung und Netzwerk-Timeouts

### Heartbeat und Aktualität
- Heartbeat bewertet Plugin-/API-Status getrennt von der Messdatenaktualität
- konfigurierbare Anzahl aufeinanderfolgender temporärer API-Fehler bis Heartbeat 0
- Standardwert 3, Bereich 1–20
- erfolgreicher API-Lauf setzt den Fehlerzähler zurück
- veraltete Messwerte werden separat erkannt und als `-9999` übertragen

### UDP / Loxone
- dynamisch erkannte Werte auswählbar
- bestehende UDP-Namen soweit möglich beibehalten
- numerische Analogwerte und Boolean-Werte als `1/0`
- stabile, bereinigte `key=value`-Übertragung

### UI / Status
- deutsche responsive Oberfläche
- Version zentral aus `plugin.cfg`
- API-Erreichbarkeit und Messdatenaktualität getrennt dargestellt
- nachvollziehbares Logging ohne Secrets

### Distribution / Update
- AutoUpdate für GitHub eingerichtet
- keine GitHub Action und kein spezieller Build-Job erforderlich
- Release-Archiv wird direkt aus dem Git-Tag bezogen
- Upgrade-Sicherung um `heartbeat_state.json` ergänzt
- bestehende Konfiguration und Auth-Daten werden beim Upgrade erhalten

## 0.0.14
- robustere Bereinigung verbliebener doppelter Cron-Auslöser
- Heartbeat-Fehlerzähler an der konfigurierten Schwelle gedeckelt

## 0.0.13
- konfigurierbare Heartbeat-Entprellung für temporäre API-Fehler
- persistenter Fehlerzähler und Statusanzeige

## 0.0.12
- Bereinigung alter/doppelter Netatmo-Cron-Einträge
- Worker protokolliert Startquelle und PID zur Diagnose

## 0.0.11
- robustere Scheduler-/Worker-Sperren
- Behandlung temporärer Netatmo-API-Fehler verbessert
