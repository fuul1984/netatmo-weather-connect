# Changelog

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
