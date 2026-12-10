# EOS HA – Akkudoktor-EOS für Home Assistant

Custom-Integration, die den Optimierungsplan des [Akkudoktor-EOS](https://github.com/Akkudoktor-EOS/EOS)-Servers in Home Assistant sichtbar macht.

Sie liest den Plan über die REST-API von EOS aus und stellt ihn als Entitäten bereit. Die Anzeige als Diagramm übernimmt die Karte [eos-karte](https://github.com/dr-apple/eos-karte).

📺 **Video zur Einrichtung:** [Akkudoktor EOS in Home Assistant einrichten – Schritt für Schritt](https://youtu.be/ijQWGmM4_5A) (inkl. Einrichtungsassistent)

## Funktionen

- Einrichtungsassistent (Config-Flow) in sieben Schritten:
  1. EOS-Server (Host, Port), die Verbindung wird geprüft
  2. Standort (Breiten- und Längengrad, Vorgabe aus Home Assistant)
  3. PV-Flächen: Peakleistung, Neigung, Ausrichtung, AC-Leistung des Wechselrichters, beliebig viele Flächen
  4. Akku und Wechselrichter (0 Wh = kein Akku): Kapazität, Lade- und Entladeleistung, Ladestand-Grenzen, AC-Ladeleistung
  5. Strompreis (Energy-Charts, Akkudoktor oder fester Preis) und Einspeisevergütung
  5a. Bei „§14a-Tarif aus Home Assistant“: Arbeitspreis-Helfer und die Netzentgelte HT, ST, NT
  5b. PV-Prognose: Solcast-Sensoren aus Home Assistant (heute und morgen), alternativ Akkudoktor
  6. Haushaltsverbrauch pro Jahr
  7. Zusammenfassung, danach werden die Werte einmalig in den EOS-Server geschrieben
  Werte, die du später in der EOS-Oberfläche änderst, werden beim Neustart nicht überschrieben.
- Sensoren:
  - `Plan erstellt` und `Plan gültig bis` (Zeitstempel)
  - `Gesamtkosten Plan`, `Gesamterlöse Plan`, `Verluste Plan`
  - je gesteuertem Gerät ein Sensor mit dem aktuellen Betriebsmodus, Attribute mit Faktor, nächstem Modus und Zeitpunkt
- Dienst `eos_ha.run_optimization`: startet im EOS eine neue Optimierung.
- Proxy-Endpunkt `/api/eos_ha/solution` (mit Anmeldung) für die Karte.
- Aktualisierung alle 5 Minuten.

## Voraussetzungen

- Ein laufender EOS-Server, z. B. das Add-on oder ein Docker-Container (Port 8503).
- Home Assistant 2024.8 oder neuer.

## Einrichtung Schritt für Schritt

Der Assistent führt durch alle Angaben. Du kannst jeden Schritt mit „Weiter“ bestätigen, die Vorgaben passen für die meisten Anlagen. Am Ende steht eine Zusammenfassung, erst dann werden die Werte in EOS geschrieben.

| Schritt | Feld | Bedeutung | Vorgabe |
|---|---|---|---|
| 1 EOS-Server | Host, Port | Adresse des EOS-Servers. Die Verbindung wird sofort geprüft. | Port 8503 |
| 2 Standort | Breitengrad, Längengrad | Für Sonnenstand und Wetter. | Standort aus Home Assistant |
| 3 PV-Fläche | Peakleistung (kWp) | Leistung des Moduls oder der Gruppe (DC) | 5 |
| | Neigung (°) | 0 = waagerecht, 90 = senkrecht | 30 |
| | Ausrichtung (°) | 180 = Süd, 90 = Ost, 270 = West | 180 |
| | AC-Leistung Wechselrichter (W) | Maximale Leistung, die der Wechselrichter abgibt | 5000 |
| | Weitere PV-Fläche | Für jede weitere Dachfläche oder Ausrichtung einmal wiederholen | aus |
| 4 Akku | Kapazität (Wh) | 0 = kein Akku | 10000 |
| | Max. Ladeleistung / Entladeleistung (W) | Grenzen des Akkus | je 5000 |
| | Mindest- / Maximal-Ladestand (%) | Der Akku wird nicht unter bzw. über diese Grenzen gefahren | 10 / 100 |
| | Max. AC-Ladeleistung aus dem Netz (W) | Wie stark der Akku aus dem Netz geladen werden darf | 3000 |
| 5 Strompreis | Strompreis-Quelle | Börsenpreis (Energy-Charts oder Akkudoktor), fester Preis oder §14a-Tarif aus Home Assistant | Energy-Charts |
| | Fester Strompreis (€/kWh) | Nur bei „Fester Strompreis“ | 0,30 |
| | Einspeisevergütung (€/kWh) | Vergütung für eingespeisten Strom | 0,08 |
| 5a §14a-Tarif | Arbeitspreis-Helfer | Helfer mit dem Arbeitspreis in €/kWh. Er enthält bereits das HT-Netzentgelt, das die Integration je Stunde ersetzt. | `input_number.aktueller_strom_arbeitspreis_pro_kwh` |
| | Netzentgelt HT / ST / NT (€/kWh) | Netzentgelte der drei Stufen. Nur für Winter (Okt–Mär) gelten HT 18–22 Uhr und NT 0–6 Uhr. | 0,0878 / 0,0670 / 0,0182 |
| 5b PV-Prognose | Solcast aus Home Assistant nutzen | Stündlich werden die Solcast-Werte an EOS übergeben. | aktiv |
| | Solcast-Sensor heute / morgen | Die Solcast-Sensoren mit den Stundenwerten | `sensor.solcast_pv_forecast_prognose_heute` / `…_morgen` |
| 6 Verbrauch | Jahresverbrauch (kWh) | Ohne Wärmepumpe und E-Auto, sofern du keine Messwerte einspielst | 3500 |
| 7 Zusammenfassung | | Prüfen und „Absenden“ | |

Hinweise:

- Der Schritt „§14a-Tarif“ erscheint nur, wenn du „§14a-Tarif aus Home Assistant“ wählst. Die Solcast-Auswahl kommt danach.
- Die PV-Flächen musst du in EOS nicht separat pflegen. Die Summe der AC-Leistungen legt die Wechselrichter-Grenze fest.
- Änderungen in der EOS-Oberfläche bleiben nach dem Neustart erhalten, weil der Assistent nur einmal schreibt.
- Eine Einrichtung kannst du jederzeit zurücksetzen, indem du die Integration entfernst und neu hinzufügst.

Nach der Einrichtung:

1. Warte etwa eine Minute. Die Sensoren „Plan erstellt“ und „Plan gültig bis“ sollten Werte zeigen.
2. Bei Solcast werden die Werte stündlich aktualisiert (5 Minuten nach der vollen Stunde).
3. Hat EOS keinen Plan, prüfe unter Einstellungen → System → Protokolle die Meldungen von „eos_ha“.

## Installation über HACS

1. HACS → Integrationen → Menü → Benutzerdefinierte Repositories → dieses Repository als Typ „Integration“ hinzufügen.
2. Integration installieren und Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → „Akkudoktor EOS“.

## Solcast- und §14a-Sync (ab 0.2.0)

Stündlich (5 Minuten nach der vollen Stunde) und einmal beim Start übernimmt die Integration:

- **PV-Prognose:** Die stündlichen Werte der Solcast-Sensoren (`detailedHourly`, heute und morgen) werden als Watt je Stunde an EOS geschrieben. Lücken werden nicht mit Null gefüllt. Reicht die Prognose nicht für 24 Stunden, wird nichts geschrieben.
- **§14a-Strompreis:** Der Arbeitspreis aus dem HA-Helfer wird je Stunde um das passende Netzentgelt angepasst. Winter (Okt–Mär): HT 18–22 Uhr, NT 0–6 Uhr, sonst ST. Sommer: durchgehend ST. Das entspricht dem Template-Helfer „Aktueller Strompreis §14a“.
- Danach startet die Integration eine neue Optimierung in EOS.

## Gerätesteuerung (ab 0.3.0, optional)

Der Plan kann direkt auf Geräte übertragen werden. Das ist in den **Optionen der Integration** (Einstellungen → Geräte & Dienste → Akkudoktor EOS → Konfigurieren) abschaltbar. Jeder Teil ist einzeln wählbar und standardmäßig aus:

| Option | Wirkung |
|---|---|
| Gerätesteuerung aktiv | Hauptschalter. Aus = es passiert nichts. |
| Betriebsmodus-Auswahl (select) | Eine `select`-Entität, z. B. `select.batteries_betriebsmodus` |
| Zuordnung EOS-Modus = Option | Eine Zeile pro Modus, z. B. `NON_EXPORT=maximise_self_consumption` |
| Knopf zum Beenden der Zwangsladung (button) | Eine `button`-Entität |
| Knopf drücken, wenn die Zwangsladung endet | Drückt den Knopf, sobald der Plan die Zwangsladung verlässt |

Die Aktionen laufen nach jeder Plan-Aktualisierung (alle 5 Minuten). Ein Eintrag wird nur ausgeführt, wenn die Entität gewählt und der Modus zugeordnet ist. Fehler werden im Protokoll gemeldet und brechen die Aktualisierung nicht ab.

Die Namen der Optionen im Huawei-Wechselrichter (z. B. `forcible_charge`) kannst du unter Entwicklerwerkzeuge → Zustände bei der `select`-Entität nachsehen.

## Verschleiß und Zwangsladung (ab 0.4.0)

- **Verschleißkosten Akku** (Setup-Assistent, Schritt Akku): Jeder Zyklus kostet den Akku etwas Lebensdauer. EOS bekommt den Wert als `levelized_cost_of_storage_amt_kwh`. Vorgabe 0,10 €/kWh ist eine Schätzung. Darunter lohnt sich das Nachladen aus dem Netz bei üblichen Tarifen meist nicht, deshalb plant EOS dann keine Zwangsladung. Bei bestehenden Installationen wird die Vorgabe einmal beim Start gesetzt.
- **Zwangsladung über Huawei** (nur in den Optionen, standardmäßig aus, nicht im Setup-Assistenten): Wenn der Plan `FORCED_CHARGE` verlangt, startet die Integration `huawei_solar.forcible_charge` mit Dauer bis zur nächsten Plan-Anweisung und Leistung = Faktor × maximale Ladeleistung. Beim Verlassen des Modus wird `huawei_solar.stop_forcible_charge` aufgerufen. Gewählt wird die Huawei-Batterie als Gerät.

Ohne dynamischen Stromtarif bringt das Nachladen aus dem Netz kaum etwas. Der Preisunterschied liegt meist unter 10 Cent pro kWh, und der Verschleiß frisst ihn auf. Deshalb ist die Zwangsladung standardmäßig aus. Der Verschleißwert lässt sich in EOS unter `devices/batteries/battery1/levelized_cost_of_storage_amt_kwh` ändern.

## Bekannte Probleme

- **EOS 0.4.0rc5 mit Akkudoktor-PV-Prognose:** (Mit Solcast-Sync umgehbar.) Die Remote-Prognose schlägt im Test fehl. Die API lehnt Ausrichtung 0 ab, und die Antwort passt nicht zum Format, das EOS erwartet (`meta.horizont` fehlt). Dadurch entsteht kein Plan. Der Assistent schreibt die Werte trotzdem korrekt. Sobald EOS das behoben hat, läuft die Optimierung ohne Änderung an dieser Integration.

## Hinweise

- Diese Integration steuert keine Geräte. Sie zeigt den Plan an und kann die Optimierung starten. Umsetzen müssen Automationen.
- Getestet gegen EOS `0.4.0rc5` mit einer synthetischen Konfiguration (1 Akku, 1 Wechselrichter, 24-h-Horizont) und seit 10.12.2026 im Betrieb mit einer echten Anlage (4 PV-Flächen, Solcast, §14a-Tarif).

## Entwicklung

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python pytest-homeassistant-custom-component
.venv/bin/python -m pytest -q tests
```

Die Testdaten liegen unter `tests/fixtures/` und stammen aus einem echten EOS-Lauf.

## Panel in der Seitenleiste (ab 0.5.0)

Seit 0.5.0 gibt es in Home Assistant einen Menüpunkt **EOS** in der Seitenleiste.

- **Plan:** Gesamtkosten, Erlöse, Anweisungen und Stundenwerte aus EOS. Der Knopf „Neu berechnen“ startet eine Berechnung.
- **Einstellungen:** PV-Flächen, Akku, AC-Laden, fester Preis, Einspeisung und Jahresverbrauch. „Speichern und neu berechnen“ prüft die Werte, schreibt sie in die Integration und an EOS.

Die EOS-App wird dafür nicht mehr gebraucht.

## Steuerung im Panel (ab 0.6.0)

Im Panel gibt es den Tab **Steuerung**. Dort stellst du ein, was EOS umsetzen darf:

- **Akku-Betriebsmodus:** Auswahl-Entität und Zuordnung von EOS-Modus zu Option, z. B. `NON_EXPORT=maximise_self_consumption`.
- **Zwangsladung (Huawei):** Geräte-ID des Akkus, optional Stopp-Knopf.
- **Pro Bereich ein Schalter „Automatisch“:** Aus heißt, die Integration zeigt nur einen Vorschlag im Plan-Tab und schaltet nichts.

Die Steuerung ist standardmäßig aus.

## Tesla-Ladeplanung (ab 0.7.0, optional)

Im Tab **Steuerung** gibt es den Bereich **Tesla (Ladeplanung)**. Dort stellst du ein:

- Akkugröße (nutzbar, kWh), Ziel-Ladestand und Abfahrtszeit.
- Ziel-Modus: Ziel-SoC bis zur Abfahrt, nur Ziel-SoC oder nur Abfahrt (voll bis dahin).
- Ladequelle: PV-Überschuss, Netzstrom in günstigen Zeiten oder beides.
- Ladestand-Sensor (Standard `sensor.snow_battery`) und Ladelimit-Entität (Standard `number.snow_charge_limit`).

Beim Speichern schickt die Integration das Auto und seinen aktuellen Ladestand an EOS und berechnet neu. Das Ladelimit wird noch nicht gesetzt, das folgt im nächsten Schritt.
