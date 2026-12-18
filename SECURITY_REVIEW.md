# Security-Review – Version 1.2.0

Stand: 18. Dezember 2026. Grundlage: Release 1.1.0; Review aus GitHub Issue #2 (DiabloVmax1200), übernommen und erweitert. Der offizielle Release 1.2.0 basiert auf dem praxiserprobten Teststand 1.1.2 ohne funktionale Codeänderungen.

| Befund | Massnahme |
| --- | --- |
| Legacy-Login | Nur OAuth; Migration entfernt gespeicherte Kontozugangsdaten und Web-Session-Datei. Alte externe Backups werden nicht verändert, serverseitiger Session-Widerruf nicht automatisiert. |
| UDP-Validierung | Numerische endliche Werte; ungültige Schlüssel/Werte werden verworfen, normale Unicode-Namen bleiben erhalten. |
| Ungültiger Messwert | Einzelwert überspringen; übrige Messwerte weiterverarbeiten. |
| UDP-Auswahl | Gemeinsamer Lock und Merge neuer Schlüssel; bestehende Auswahl bleibt erhalten. |
| Dateirechte | Private temporäre Dateien und atomare Dateiersetzung. |
| Speichern | Konfiguration nicht speichern, wenn OAuth-Speichern fehlschlägt; gemeinsame Sperre bei Token-Erneuerung. |
| Pfade | Absolute LoxBerry-Pfade; kein Fallback auf das Arbeitsverzeichnis. |
| API | Antwortlimit 5 MiB; keine HTTP-Redirects; HTTPS und Zertifikatsprüfung bleiben bestehen. |
| Weitere Punkte | Explizite Imports, Interpolation deaktiviert, Heartbeat-Key validiert. |

## Prüfung
Am 18.12.2026: 27 automatisierte Tests erfolgreich, darunter Regressionen des bisherigen Schedulers und Heartbeats, OAuth-Refresh und UDP mit simulierter Netatmo-API, ungültige Messwerte, Unicode, paralleles Speichern, Migrationsskripte und CGI-Speichern mit echtem Config::Simple 4.59 (simulierte Requests und LoxBerry-Umgebung). Python-, Perl- und Shell-Syntax geprüft. Der Testlauf wird mit `python3 -m unittest discover -s tests -v` gestartet; die CGI-Tests benötigen Config::Simple und werden andernfalls übersprungen. Weitere LoxBerry-Abhängigkeiten in diesen Tests werden simuliert.

Beim ursprünglichen Security-Testbuild waren vollständige LoxBerry-Installation, echte Netatmo-API und Miniserver noch nicht praktisch geprüft. AutoUpdate war im Testpaket deaktiviert.

**Vor dem Upgrade:** OAuth bereits in 1.1.0 einrichten und den Abruf testen. Plugin-Konfiguration vorab privat sichern. Legacy-only-Installationen funktionieren ohne Umstellung nicht weiter.

**Nachprüfung Version 1.1.1:** Nur Versionsangaben angepasst; Programmcode und Sicherheitsmassnahmen unverändert. 23 Tests erneut erfolgreich, 4 CGI-Tests wegen fehlendem Config::Simple in dieser Testumgebung übersprungen. Python- und Shell-Syntax erneut erfolgreich geprüft.

**Nachbesserung Version 1.1.2:** Bei bekannten, veralteten Messwerten verhindert der sichere numerische Ersatzwert, dass Loxone einen alten gültigen Wert behält, wenn der neue Rohwert ungültig ist. Upgrade-Skripte warten auf aktive Worker, schützen die Sicherung zwischen den Installationsphasen und übernehmen einen jüngeren vorhandenen Refresh-Token statt ihn zurückzusetzen. Die zeitlich begrenzte Sperre wird beim Abschluss entfernt und verfällt bei einem Abbruch. Der reale Installationsablauf blieb zu diesem Zeitpunkt offen.

**Nachprüfung 1.1.2:** 31 Tests erkannt, 26 erfolgreich, 5 CGI-Tests mangels echtem Config::Simple übersprungen. Python-/Shell-Syntax erfolgreich; Perl-Syntax mit simulierten Modulabhängigkeiten erfolgreich. Die neuen Regressionstests prüfen insbesondere Ersatzwerte bei ungültigen veralteten Daten, die Upgrade-Sperre, eine während der Sicherung gerade abgeschlossene Token-Rotation sowie den Erhalt eines neueren vorhandenen Refresh-Tokens. AutoUpdate war im internen Testpaket deaktiviert; der Praxistest stand zum Zeitpunkt der Labortests noch aus.

## Praxistest des Teststands 1.1.2 (18.12.2026)

Der Anwender testete 1.1.2 auf seinem LoxBerry. Die bereitgestellten Logs zeigen einen erfolgreichen manuellen Abruf um 06:50:57, die automatische Wiederaufnahme nach temporären HTTP-503-Fehlern um 07:21 bzw. 07:36 und eine erfolgreiche automatische OAuth-Token-Erneuerung um 09:16:02. Weitere reguläre Abrufe waren bis 09:36:03 erfolgreich. Bei den erfolgreichen protokollierten Läufen waren alle 56 ausgewählten Werte aktuell. Der Logausschnitt umfasst auch Zeiträume vor der Installation von 1.1.2; ein kompletter Netzwerkmitschnitt ist nicht Bestandteil dieser Prüfung.

Die veröffentlichbare Version 1.2.0 übernimmt den geprüften Funktionscode aus 1.1.2. Versionierung und Release-Metadaten wurden angepasst; AutoUpdate ist wieder aktiviert. Ein reales AutoUpdate aus dem künftig veröffentlichten Git-Tag bleibt nach dessen Veröffentlichung praktisch zu bestätigen.

## Abschlussprüfung Version 1.2.0

Der Release-Stand wurde erneut mit `python3 -m unittest discover -s tests -v` geprüft: 31 Tests erkannt, 26 erfolgreich, 0 fehlgeschlagen, 5 CGI-Tests mangels echtem Config::Simple übersprungen. Python- und Shell-Syntax erfolgreich. Die produktive LoxBerry-Umgebung und der tatsächliche Update-Download wurden in dieser Testumgebung nicht nachgestellt. Die Funktionsdateien und Tests sind byte-identisch mit dem Teststand 1.1.2; nur die Release-Metadaten, die Versions-Fallbacks der Installationsskripte und die Dokumentation ändern sich.
