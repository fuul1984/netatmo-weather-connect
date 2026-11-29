# Netatmo Weather Connect 1.0.2 – Wiki-Ergänzung

## Behobener Fehler

Bei Modulnamen mit Umlauten/`ß` wie `Büro` und `Außenmodule` wurde die UDP-Auswahl beim Speichern teilweise auf „Aus“ gesetzt. Version 1.0.2 speichert die gewählten Werte zuverlässig.

## UDP-Kompatibilität

Die bekannten Schlüssel im Format `Station.Modul.Messwert` bleiben erhalten. Bestehende Loxone-Eingänge müssen nicht angepasst werden. Einstellungen und ausgewählte Werte werden beim Update übernommen.

## Prüfung nach Update

1. Im UDP-Reiter Werte mit Sonderzeichen aktivieren und speichern.
2. Die Seite neu laden; die Auswahlschalter müssen aktiviert bleiben.
3. Im Log prüfen, ob die zugehörigen `key=value`-UDP-Pakete mit ihren bisherigen Namen versendet werden.
