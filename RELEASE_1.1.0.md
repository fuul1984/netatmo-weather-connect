# Netatmo Weather Connect v1.1.0 – Worker-Stabilität & Logging

Dieses Release verbessert die Zuverlässigkeit des Netatmo Weather Connect Plugins im Dauerbetrieb und macht die Diagnose von API-, Worker- und UDP-Problemen übersichtlicher. Bestehende Loxone-Eingänge und Netatmo-Einstellungen bleiben kompatibel.

## Neuerungen

- **Robuste Worker-Sperren:** Linux-Kernel-Sperren (flock) ersetzen die früheren PID-basierten Sperren. Verwaiste Sperrdateien und wiederverwendete PIDs können reguläre Abrufe nicht mehr wie bisher blockieren. Echte parallele Worker-Läufe werden weiterhin unterbunden.
- **Unabhängiger Minuten-Heartbeat:** Der Scheduler startet den Worker unabhängig vom API-Abruf. Der Heartbeat wird weiterhin jede Minute gesendet; das reguläre API-Abrufintervall bleibt unverändert.
- **Worker-Zeitlimit:** Ein internes Zeitbudget und ein zusätzlicher externer Prozess-Timeout schützen vor dauerhaft blockierenden Abrufen. Sperren werden beim Prozessende automatisch freigegeben.
- **Übersichtlicheres Logging:** INFO zeigt Worker-Start, API-Ergebnis, Anzahl Geräte, Module, Messwerte und UDP-Telegramme, Laufzeit und Heartbeat-Zustandsänderungen. DEBUG ergänzt einzelne Messwerte und Telegramme sowie unveränderte Heartbeats.
- **Prozesssichere Logrotation:** Scheduler und Worker teilen sich dieselbe Logdatei. Standardgrenze 2,5 MiB pro Datei mit einer Vorgängerdatei (insgesamt rund 5 MiB). Individuell konfigurierte Grenzen bleiben erhalten.
- **Verbesserte Statusanzeige:** Letzter Worker-Start und Worker-Laufzeit werden angezeigt. Ein bereits laufender Worker oder ein fehlgeschlagener manueller Abruf wird verständlich gemeldet.

## Kompatibilität und Update

- Benötigt LoxBerry **4.0.0 oder neuer**.
- Die veröffentlichten UDP-Namen, Messwertauswahl, OAuth-Tokens, Miniserver-Zuordnung, Abrufintervalle, Heartbeat-Schwelle und Ersatzwerte bleiben unverändert.
- Alle Verbesserungen der Versionen 1.0.1 und 1.0.2, insbesondere die sichere UDP-Auswahl bei Umlauten und Sonderzeichen, sind enthalten.
- Nach dem Update bleibt der gewohnte 5-Minuten-Abruf (Standardeinstellung) bestehen. Ein neuer OAuth-Login oder eine Anpassung der Loxone Config ist normalerweise nicht erforderlich.

Installation beziehungsweise Update über die LoxBerry-Pluginverwaltung. Für die erweiterte Diagnose unter **Einstellungen → Log-Detailgrad** bei Bedarf DEBUG auswählen und anschliessend wieder auf INFO zurückstellen.

Vielen Dank an alle Tester und Anwender für ihre Rückmeldungen!
