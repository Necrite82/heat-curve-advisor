// Heat Curve Advisor – settings tab of the sidebar page (admins only).
// Reads "heat_curve_advisor/config", saves with "heat_curve_advisor/update".

const T = {
  de: {
    intro: "Hier stellst du alles ein, was der Assistent zum Auswerten braucht. Jede Einstellung ist erklärt. Gespeichert wird erst mit „Speichern“ – danach startet die Integration mit den neuen Werten neu. An deiner Heizung ändert sich dadurch nichts (Ausnahme: Automatik, siehe unten).",
    save: "Speichern", discard: "Verwerfen", unsaved: "Ungespeicherte Änderungen", saved: "Gespeichert. Die Integration startet mit den neuen Einstellungen neu.", errorsFound: "Bitte die markierten Felder prüfen.",
    none: "– nicht verwendet –", current: "Aktuell", stats: "mit Langzeitstatistik", noStats: "ohne Langzeitstatistik – kann nicht ausgewertet werden", notAdded: "Eingabe noch nicht hinzugefügt – beim Speichern wird sie übernommen.", changed: "Die Einstellungen wurden inzwischen an anderer Stelle geändert, deshalb wurde nichts gespeichert. „Verwerfen“ lädt den aktuellen Stand.", failed: "Das hat nicht geklappt: {e}. Bitte noch einmal versuchen.", notFound: "Entität nicht gefunden",
    pick: "Entität suchen (Name oder ID eintippen)", add: "Hinzufügen", remove: "Entfernen",
    s_general: "1 · Außentemperatur und Startdatum",
    s_general_i: "Die Heizkurve hängt von der Außentemperatur ab. Wähle den Fühler, mit dem deine Wärmepumpe regelt – nicht einen beliebigen Wetterdienst.",
    outdoor: "Außentemperatur", outdoor_h: "Der Außenfühler der Wärmepumpe bzw. des Reglers. Pflichtfeld.",
    outdoor_damped: "Gedämpfte Außentemperatur (optional)", outdoor_damped_h: "Viele Regler rechnen mit einer über Stunden gemittelten Außentemperatur (Buderus/EMS-ESP: „gedämpfte Außentemperatur“). Gibt es sie, wähle sie – die Kurve wird dann genauer.",
    data_from: "Daten verwenden ab (optional)", data_from_h: "Ältere Daten werden für Kurve und Räume ignoriert. Sinnvoll, wenn du vor Kurzem die Heizkurve geändert, eine Nachtabsenkung abgeschaltet oder Raumfühler getauscht hast. Leer = alle Daten.",
    s_circuit: "2 · Heizkreis",
    s_circuit_i: "Angaben zu deinem Heizkreis. Sie bestimmen, wie vorsichtig der Assistent empfiehlt.",
    emitter: "Wärmeübergabe", emitter_h: "Fußbodenheizung reagiert über Tage, Heizkörper über Stunden. Bei Fußbodenheizung wartet der Assistent länger und schlägt kleinere Schritte vor.",
    emitters: { radiators: "Heizkörper", underfloor: "Fußboden-/Wandheizung", mixed: "Gemischt", fan_coils: "Gebläsekonvektoren / Heizkörper mit Lüftern" },
    flow_target: "Vorlauftemperatur Soll", flow_target_h: "Die Temperatur, die der Regler anfordert (oft „Soll“, „berechnet“ oder „target“). Nicht die gemessene! Pflichtfeld.",
    flow_actual: "Vorlauftemperatur Ist (optional)", flow_actual_h: "Gemessener Vorlauf. Wird für Plausibilitätsprüfungen genutzt.",
    return_temp: "Rücklauftemperatur (optional)", return_temp_h: "Gemessener Rücklauf. Daraus ergibt sich die Spreizung.",
    max_flow: "Maximale Vorlauftemperatur (°C)", max_flow_h: "Wie am Regler eingestellt. Empfehlungen gehen nie darüber hinaus.",
    s_curve: "3 · Heizkurve",
    s_curve_i: "Damit Empfehlungen in den Begriffen deines Reglers kommen, wähle die Art deiner Heizkurve und trage die aktuellen Werte ein. Gibt es einen Wert als Entität in Home Assistant, wähle sie zusätzlich – dann erkennt der Assistent Änderungen selbst.",
    curve_model: "Art der Heizkurve",
    models: { buderus: "Bosch / Buderus (Auslegung, Fußpunkt, Anhebung)", viessmann: "Viessmann (Neigung, Niveau)", vaillant: "Vaillant (Heizkurven-Zahl)", points: "Zwei Punkte (Daikin, Panasonic, andere)", none: "Unbekannt / nicht angeben" },
    params: {
      design: ["Auslegungstemperatur (°C)", "Vorlauf bei der kältesten Auslegungs-Außentemperatur."],
      footpoint: ["Fußpunkt (°C)", "Vorlauf bei etwa 20 °C außen."],
      offset: ["Anhebung (K)", "Verschiebt die ganze Kurve parallel nach oben oder unten."],
      t_design: ["Auslegungs-Außentemperatur (°C)", "Kälteste Außentemperatur, für die die Anlage ausgelegt ist (oft −10 bis −16 °C)."],
      slope: ["Neigung", "Steilheit der Kurve."], level: ["Niveau (K)", "Parallelverschiebung."],
      room_set: ["Raumsolltemperatur (°C)", "Am Regler eingestellte Wunschtemperatur."], curve: ["Heizkurven-Zahl", "Laut Regler, z. B. 0,6."],
      vl_cold: ["Vorlauf am kalten Punkt (°C)", ""], vl_warm: ["Vorlauf am warmen Punkt (°C)", ""], t_cold: ["Außentemperatur kalter Punkt (°C)", ""], t_warm: ["Außentemperatur warmer Punkt (°C)", ""],
    },
    entityFor: "Entität für diesen Wert (optional)",
    s_energy: "4 · Energie und Störzeiten",
    s_energy_i: "Mit der Wärmemenge berechnet der Assistent Wärmeverlust und Heizlast. Am besten ist ein eigener Wärmemengen- oder Stromzähler der Wärmepumpe; interne Werte der Wärmepumpe gehen auch. Ein Hauszähler oder der Hausverbrauch vom Wechselrichter ist für die Wärmepumpe ungeeignet.",
    heat_heating: "Wärmemenge Heizen", heat_heating_h: "Zählerstand in kWh (steigt nur an). Nötig für Wärmeverlust und Heizlast.",
    elec_heating: "Strom Heizen (optional)", elec_heating_h: "Zählerstand in kWh. Nötig für Arbeitszahl und Kosten der Wärmepumpe.",
    heat_dhw: "Wärmemenge Warmwasser (optional)", heat_dhw_h: "Zählerstand in kWh. Stunden mit Warmwasserbereitung werden aus der Kurvenauswertung genommen.",
    elec_dhw: "Strom Warmwasser (optional)", elec_dhw_h: "Zählerstand in kWh.",
    flags: "Störzeiten (optional)",
    flags_h: "Ein/Aus-Entitäten, die „an“ sind, wenn die Wärmepumpe gerade NICHT normal heizt. Diese Stunden werden nicht ausgewertet. Typisch sind: Warmwasser laden (suche nach „Laden“, „Warmwasser“, „DHW“), Abtauen (oft „Abtauen“, „Defrost“ oder „4-Wege-Ventil“ – das Ventil schaltet beim Abtauen um), Sperrzeit des Netzbetreibers („EVU“, „Sperre“) und Heizstab („Zusatzheizung“, „Heizstab“). Wenn du unsicher bist, lass das Feld leer – Warmwasser wird über die Wärmemenge trotzdem erkannt.",
    compressor: "Verdichter bzw. Brenner läuft (optional)", compressor_h: "Ein/Aus-Entität des Verdichters (Wärmepumpe) oder Brenners (Kessel). Daraus werden Starts pro Tag und mittlere Laufzeit (Takten) berechnet.", sun: "Sonne: PV-Leistung oder Einstrahlung (optional)", sun_h: "Gemessener Wert, keine Prognose. Nächte nach sonnigen Tagen zählen in der Raumauswertung weniger.",
    heat_source: "Wärmeerzeuger", heat_source_h: "Was erzeugt die Wärme? Davon hängen Effizienz-Werte, Kosten je Grad Vorlauf und Hinweise ab. Hybrid (Wärmepumpe + Kessel): vorerst den Haupterzeuger wählen.",
    sources: { air_hp: "Luft-Wärmepumpe", ground_hp: "Sole/Wasser-Wärmepumpe (Erdwärme)", condensing: "Gas- oder Öl-Brennwertkessel", boiler: "Gas- oder Ölkessel ohne Brennwert", biomass: "Pellet- oder Holzkessel", district: "Fernwärme" },
    design_outdoor: "Norm-Außentemperatur (°C)", design_outdoor_h: "Kälteste Außentemperatur, für die das Haus ausgelegt ist (oft im Heizlast-Bericht; in vielen Teilen Deutschlands −10 bis −14 °C).",
    fuel: "Brennstoff-Zähler (optional)", fuel_h: "Nur für Kessel: Gas (m³ oder kWh), Öl (Liter) oder Pellets (kg). Ohne Wärmezähler wird daraus die Wärme geschätzt.",
    fuel_factor: "kWh je Einheit (optional)", fuel_factor_h: "Leer = automatisch: Gas 10 kWh/m³, Öl 10 kWh/l, Pellets 4,8 kWh/kg. Genauer Gas-Wert steht auf der Gasrechnung.",
    fuel_efficiency: "Nutzungsgrad (optional)", fuel_efficiency_h: "Leer = Faustwert: Brennwert 0,95, ohne Brennwert 0,85, Pellets/Holz 0,85.",
    source_temp: "Soletemperatur (optional)", source_temp_h: "Nur Sole/Wasser-Wärmepumpe: Sole-Eintritt. Damit werden die Kosten je Grad aus deiner eigenen Arbeitszahl berechnet.",
    costs_h4: "Kosten", power: "Aktuelle Leistung (optional)", power_h: "Elektrische Leistung der Wärmepumpe jetzt (W oder kW), für „Jetzt: kW und Kosten je Stunde“.",
    price_source: "Energiepreis", price_source_h: "Nur der Arbeitspreis je kWh, ohne Grundpreis.", ep_entity: "Im Energie-Dashboard: {e}.", ep_number: "Im Energie-Dashboard: {n} je kWh.", ep_number_unit: "Im Energie-Dashboard: {n} je Einheit des dortigen Zählers.", ep_none: "Im Energie-Dashboard ist kein Preis hinterlegt.",
    price_sources: { energy: "Wie im Energie-Dashboard", entity: "Eigene Entität", fixed: "Fester Wert", none: "Keine Kosten anzeigen" },
    price_entity: "Preis-Entität", price_entity_h: "Preis je kWh (bei Kesseln je m³, Liter oder kg), z. B. Tibber, Octopus oder ein eigener Sensor.",
    price_fixed: "Fester Preis", price_fixed_h: "In deiner Währung je kWh (bei Kesseln je m³, Liter oder kg), z. B. 0,3074. Eine Änderung gilt ab jetzt – bereits berechnete Stunden behalten ihren Preis.",
    fixed_costs: "Feste Kosten pro Monat (optional)", fixed_costs_h: "Grundpreis oder Zählergebühr, falls die Heizung einen eigenen Zähler hat. Wird getrennt angezeigt, nie im kWh-Preis.",
    pv_share: "Strom aus PV und Akku kostenlos rechnen", pv_share_h: "Nutzt Netzbezug, PV und Akku aus dem Energie-Dashboard: Nur der Anteil aus dem Netz kostet Geld.",
    s_rooms: "5 · Räume",
    s_rooms_i: "Nur beheizte Räume eintragen. Nimm kalibrierte Fühler, wenn du welche hast. Lass Fühler an Wärmequellen (Backofen, Kaminofen, Sonnenfenster) und Geräte-Innentemperaturen weg. Räume mit Fremdwärme (z. B. Kaminofen) markieren: Sie werden angezeigt, aber nie allein als Maßstab genommen.",
    room: "Raum", target: "Wunsch °C", weight: "Gewicht", extra: "Fremdwärme",
    weight_h: "Gewicht: 0 = nur anzeigen, 1 = normal, 2–3 = wichtiger (z. B. Wohnzimmer).",
    s_analysis: "6 · Auswertung",
    s_analysis_i: "Feineinstellungen. Die Vorgaben passen für die meisten Häuser.",
    lookback_days: "Ausgewertete Tage", lookback_days_h: "Wie weit zurück Daten gelesen werden (14–365).",
    night_start: "Nacht beginnt (Uhr)", night_start_h: "Räume werden nachts ausgewertet, damit Sonne, Kochen und Besuch nicht stören.",
    night_end: "Nacht endet (Uhr)", night_end_h: "",
    max_valid_room: "Raumwerte ignorieren über (°C)", max_valid_room_h: "Höhere Werte gelten als Störung (Sonne, Kaminofen) und werden nicht ausgewertet.",
    advice_repairs: "Hinweise unter Reparaturen anzeigen", advice_repairs_h: "Zum Beispiel „Raum wird bei Frost zu kalt“. Einzelne Hinweise kannst du unter Reparaturen ignorieren. Es wird nie etwas verändert.",
    s_virtual: "7 · Virtueller Raumfühler und Automatik",
    s_virtual_i: "Der virtuelle Raumfühler bildet den Median ausgewählter Räume; Ausreißer (z. B. am Kaminofen) werden verworfen. Optional kann er in deine Regelung geschrieben werden („Automatik“) – nur wenn du das ausdrücklich einschaltest.",
    virtual_rooms: "Räume für den virtuellen Raumfühler",
    virtual_write: "In die Heizungsregelung schreiben (Automatik)",
    virtual_target: "Ziel-Entität", virtual_target_h: "Der Raumtemperatur-Eingang deines Reglers, z. B. „Raumtemperatur Fernbedienung“ (EMS-ESP: remotetemp).",
    virtual_stop_value: "Wert beim Stoppen (optional, in der Einheit des Reglers)", virtual_stop_value_h: "Wird einmal geschrieben, wenn das Schreiben ausgeschaltet wird oder mangels Raumdaten stoppt – damit der Regler nicht mit einem eingefrorenen Wert weiterregelt. EMS-ESP: −1 schaltet den Fernfühler ab (bitte in der Doku deines Reglers prüfen). Leer = nichts schreiben.",
    virtual_accept: "Ich habe den Warnhinweis gelesen und übernehme das Risiko",
    warning: "⚠️ Mit der Automatik schreibt der Heizkurven-Assistent Werte in deine Heizungsregelung. Falsche oder fehlende Werte können dazu führen, dass Räume auskühlen oder überheizen, die Anlage häufiger taktet oder Bauteile (z. B. Verdichter, Pumpe, Heizstab) stärker belastet werden. Du aktivierst die Funktion freiwillig, auf eigenes Risiko und ohne Gewähr. Die Entwickler haften nicht für Schäden an Heizung, Gebäude oder sonstigen Komponenten oder für Mehrkosten.",
    rules: "Eingebaute Sicherungen: Werte nur zwischen 15 und 26 °C · Schreiben höchstens alle 5 Minuten und nur bei Änderung · ein Raumfühler zählt als aktiv, solange er sich meldet (auch mit gleichem Wert) · melden weniger als zwei Räume einen plausiblen Wert, der jünger als 2 Stunden ist, wird nicht mehr geschrieben und der „Wert beim Stoppen“ gesendet · jeder Schreibfehler erscheint unter Einstellungen → Reparaturen · Abschalten jederzeit über den Schalter „Virtuelle Raumtemperatur schreiben“.",
    status: "Status jetzt", st_value: "Virtueller Raumfühler", st_reported: "Letzte Meldung eines Raums", st_written: "Zuletzt geschrieben", st_stop: "Wert beim Stoppen", st_off: "Automatik aus – es wird nichts geschrieben.",
    s_backup: "8 · Sicherung deiner Heizungseinstellungen",
    s_backup_i: "Bei der Installation hat der Assistent alle Einstellungen deines Reglers gespeichert (Ausgangswerte). Sie werden nie automatisch überschrieben. Ansehen, neu speichern und wiederherstellen kannst du sie im Einstellungsmenü der Integration – dort mit Vorschau und ausdrücklicher Bestätigung.",
    backup_ts: "Gespeichert am", open_options: "Zum Einstellungsmenü der Integration",
    s_remove: "9 · Integration entfernen",
    s_remove_i: "Willst du den Heizkurven-Assistenten entfernen? Entscheide zuerst, was mit deinen Heizungseinstellungen passieren soll. Eine eingeschaltete Automatik wird dabei zuerst ausgeschaltet.",
    rm_restore: "Auf den Stand vor der Installation zurücksetzen",
    rm_restore_h: "Alle gesicherten Ausgangswerte werden nach einer Vorschau und deiner Bestätigung in die Regelung zurückgeschrieben.",
    rm_keep: "So lassen, wie es jetzt ist",
    rm_keep_h: "An der Heizung wird nichts geändert – zum Beispiel, wenn du die optimierte Kurve behalten willst.",
    rm_preview: "Das würde zurückgeschrieben ({ts}):", rm_nothing: "Alle Werte entsprechen bereits dem Stand vor der Installation – es gibt nichts zurückzusetzen.",
    rm_warning: "⚠️ Damit werden Werte in deine Heizungsregelung geschrieben. Prüfe danach deine Heizung. Auf eigenes Risiko und ohne Gewähr; geschrieben wird nur, was hier steht – hat sich ein Wert inzwischen geändert, wird er übersprungen.",
    skip: { missing: "gibt es nicht mehr", unavailable: "gerade nicht erreichbar", invalid: "gesicherter Wert ist keine Zahl", unit_changed: "Einheit hat sich geändert", out_of_range: "außerhalb des erlaubten Bereichs", option_missing: "Auswahl gibt es nicht mehr", changed_since_preview: "wurde inzwischen geändert", virtual_target: "wird von der Automatik beschrieben, keine Einstellung", already_set: "steht schon auf dem Ausgangswert" },
    rm_skipped: "Nicht möglich:", rm_confirm: "Ja, diese Werte in meine Heizungsregelung schreiben (auf eigenes Risiko)",
    rm_apply: "Jetzt zurücksetzen", rm_back: "Zurück",
    rm_stop_failed: "Die Automatik konnte nicht sauber gestoppt werden. Bitte den Wert am Regler prüfen – siehe Einstellungen → Reparaturen.",
    rm_written: "Zurückgeschrieben:", rm_failed: "Nicht geschrieben:",
    rm_kept: "Achtung: In {e} steht vermutlich noch die letzte virtuelle Raumtemperatur ({v}), denn es ist kein Wert beim Stoppen eingestellt. Bitte am Regler prüfen und zurücksetzen.",
    rm_done: "Fertig. Zum Entfernen: Einstellungen → Geräte & Dienste → Heat Curve Advisor → ⋮ → Löschen. Beim Löschen speichert die Integration deine Ausgangswerte zusätzlich als Datei im Konfigurationsordner und zeigt sie in einer Benachrichtigung – an der Heizung ändert das Löschen selbst nichts.",
    rm_open: "Zur Integrationsseite (dort „Löschen“)",
    err: { required: "Pflichtfeld", unknown_entity: "Entität nicht gefunden", wrong_type: "Falscher Entitätstyp", not_a_number: "Keine Zahl", out_of_range: "Außerhalb des erlaubten Bereichs", invalid: "Ungültig", already_used: "Dieser Heizkreis wird schon in einem anderen Eintrag ausgewertet", price_unit: "Diese Einheit ist kein Preis je kWh, m³, Liter oder kg", curve_impossible: "Damit ergibt sich keine Kurve: Der warme Punkt muss über dem kalten liegen, der Vorlauf bei Kälte mindestens so hoch sein wie bei Wärme und die Auslegungs-Außentemperatur höchstens bei 10 °C", no_statistics: "Dieser Sensor hat keine Langzeitstatistik (state_class fehlt) und kann nicht ausgewertet werden", same_night: "Beginn und Ende der Nacht dürfen nicht gleich sein", not_in_rooms: "Ein gewählter Raum steht nicht in der Raumliste", two_rooms: "Zum Schreiben mindestens zwei Räume wählen", stop_out_of_range: "Die Ziel-Entität erlaubt diesen Wert nicht", accept_required: "Bitte den Warnhinweis bestätigen", in_future: "Dieser Zeitpunkt liegt in der Zukunft", target_used: "In dieses Ziel schreibt schon ein anderer Eintrag" },
  },
  en: {
    intro: "Everything the advisor needs for its analysis, with explanations. Changes are stored only with “Save” – the integration then restarts with the new values. Your heating is not changed (except: automatic mode, see below).",
    save: "Save", discard: "Discard", unsaved: "Unsaved changes", saved: "Saved. The integration restarts with the new settings.", errorsFound: "Please check the marked fields.",
    none: "– not used –", current: "Current", stats: "with long-term statistics", noStats: "no long-term statistics – cannot be analysed", notAdded: "Entry not added yet – saving will add it.", changed: "The settings have been changed elsewhere in the meantime, so nothing was saved. “Discard” loads the current state.", failed: "That did not work: {e}. Please try again.", notFound: "Entity not found",
    pick: "Search entity (type name or ID)", add: "Add", remove: "Remove",
    s_general: "1 · Outdoor temperature and start date",
    s_general_i: "The heating curve depends on the outdoor temperature. Choose the sensor your heat pump uses – not just any weather service.",
    outdoor: "Outdoor temperature", outdoor_h: "The outdoor sensor of the heat pump or controller. Required.",
    outdoor_damped: "Damped outdoor temperature (optional)", outdoor_damped_h: "Many controllers use an outdoor temperature averaged over hours (“damped”). If available, select it.",
    data_from: "Use data from (optional)", data_from_h: "Older data is ignored for curve and rooms – useful after a curve change, switching off a night set-back or replacing sensors. Empty = all data.",
    s_circuit: "2 · Heating circuit", s_circuit_i: "These settings decide how carefully the advisor recommends.",
    emitter: "Heat emitters", emitter_h: "Underfloor heating reacts over days, radiators over hours. With underfloor heating the advisor waits longer and suggests smaller steps.",
    emitters: { radiators: "Radiators", underfloor: "Underfloor / wall heating", mixed: "Mixed", fan_coils: "Fan coils / radiators with fans" },
    flow_target: "Flow temperature target", flow_target_h: "The temperature the controller asks for (“target”, “calculated”), not the measured one. Required.",
    flow_actual: "Flow temperature actual (optional)", flow_actual_h: "Measured flow, used for plausibility checks.",
    return_temp: "Return temperature (optional)", return_temp_h: "Measured return; gives the flow/return spread.",
    max_flow: "Maximum flow temperature (°C)", max_flow_h: "As set on the controller. Recommendations never exceed it.",
    s_curve: "3 · Heating curve", s_curve_i: "Choose your heating curve type and enter the current values, so recommendations use your controller's terms. If a value exists as entity, select it too – changes are then detected automatically.",
    curve_model: "Heating curve type",
    models: { buderus: "Bosch / Buderus (design, foot point, offset)", viessmann: "Viessmann (slope, level)", vaillant: "Vaillant (curve number)", points: "Two points (Daikin, Panasonic, others)", none: "Unknown / do not specify" },
    params: {
      design: ["Design temperature (°C)", "Flow at the coldest design outdoor temperature."], footpoint: ["Foot point (°C)", "Flow at about 20 °C outdoor."],
      offset: ["Offset (K)", "Shifts the whole curve up or down."], t_design: ["Design outdoor temperature (°C)", "Coldest outdoor temperature the system is designed for."],
      slope: ["Slope", "Steepness of the curve."], level: ["Level (K)", "Parallel shift."], room_set: ["Room set temperature (°C)", "Desired temperature set on the controller."],
      curve: ["Curve number", "As on the controller, e.g. 0.6."], vl_cold: ["Flow at cold point (°C)", ""], vl_warm: ["Flow at warm point (°C)", ""], t_cold: ["Outdoor temp. of cold point (°C)", ""], t_warm: ["Outdoor temp. of warm point (°C)", ""],
    },
    entityFor: "Entity for this value (optional)",
    s_energy: "4 · Energy and disturbances", s_energy_i: "Heat delivered gives heat loss and heat load. A dedicated meter is best, internal values of the heat pump are fine. A whole-house meter or inverter consumption cannot be used.",
    heat_heating: "Heat delivered – heating", heat_heating_h: "Counter in kWh. Needed for heat loss and heat load.",
    elec_heating: "Electricity – heating (optional)", elec_heating_h: "Counter in kWh. Needed for the COP and the costs of the heat pump.", heat_dhw: "Heat delivered – hot water (optional)", heat_dhw_h: "Counter in kWh. Hot water hours are left out of the curve analysis.",
    elec_dhw: "Electricity – hot water (optional)", elec_dhw_h: "Counter in kWh.",
    flags: "Disturbances (optional)", flags_h: "On/off entities that are “on” while the heat pump is NOT heating normally; those hours are left out. Typical: hot water charging, defrost (often shown as “defrost” or “4-way valve”), grid operator block, backup heater. If unsure, leave empty – hot water is still recognised from the heat counter.",
    compressor: "Compressor or burner running (optional)", compressor_h: "On/off entity of the compressor (heat pump) or burner (boiler). Gives starts per day and mean runtime (cycling).", sun: "Sun: PV power or irradiance (optional)", sun_h: "Measured value, not a forecast. Nights after sunny days count less in the room analysis.",
    heat_source: "Heat source", heat_source_h: "What produces the heat? Efficiency values, the cost per degree of flow and the hints depend on it. Hybrid (heat pump + boiler): choose the main heat source for now.",
    sources: { air_hp: "Air source heat pump", ground_hp: "Ground source heat pump (brine/water)", condensing: "Gas or oil condensing boiler", boiler: "Gas or oil boiler (non-condensing)", biomass: "Pellet or wood boiler", district: "District heating" },
    design_outdoor: "Design outdoor temperature (°C)", design_outdoor_h: "Coldest outdoor temperature the house is designed for (often in the heat load report).",
    fuel: "Fuel meter (optional)", fuel_h: "Boilers only: gas (m³ or kWh), oil (litres) or pellets (kg). Without a heat meter the heat is estimated from it.",
    fuel_factor: "kWh per unit (optional)", fuel_factor_h: "Empty = automatic: gas 10 kWh/m³, oil 10 kWh/l, pellets 4.8 kWh/kg. The exact gas value is on your gas bill.",
    fuel_efficiency: "Seasonal efficiency (optional)", fuel_efficiency_h: "Empty = rule of thumb: condensing 0.95, non-condensing 0.85, pellets/wood 0.85.",
    source_temp: "Brine temperature (optional)", source_temp_h: "Ground source heat pumps only: brine entering the heat pump. Used for the cost per degree from your own COP.",
    costs_h4: "Costs", power: "Current power (optional)", power_h: "Electrical power of the heat pump right now (W or kW), for “Now: kW and costs per hour”.",
    price_source: "Energy price", price_source_h: "Energy price per kWh only, without standing charge.", ep_entity: "In the Energy dashboard: {e}.", ep_number: "In the Energy dashboard: {n} per kWh.", ep_number_unit: "In the Energy dashboard: {n} per unit of the meter chosen there.", ep_none: "No price is set in the Energy dashboard.",
    price_sources: { energy: "As in the Energy dashboard", entity: "Own entity", fixed: "Fixed value", none: "Do not show costs" },
    price_entity: "Price entity", price_entity_h: "Price per kWh (boilers: per m³, litre or kg), e.g. Tibber, Octopus or your own sensor.",
    price_fixed: "Fixed price", price_fixed_h: "Per kWh (boilers: per m³, litre or kg), e.g. 0.3074. A change applies from now on – hours already booked keep their price.",
    fixed_costs: "Fixed costs per month (optional)", fixed_costs_h: "Standing charge or meter fee if the heating has its own meter. Shown separately, never in the kWh price.",
    pv_share: "Count PV and battery energy as free", pv_share_h: "Uses grid import, PV and battery from the Energy dashboard: only the grid share costs money.",
    s_rooms: "5 · Rooms", s_rooms_i: "Only heated rooms. Prefer calibrated sensors. Leave out sensors near heat sources and device temperatures. Mark rooms with extra heat (e.g. wood stove): shown, but never the only reference.",
    room: "Room", target: "Target °C", weight: "Weight", extra: "Extra heat", weight_h: "Weight: 0 = only shown, 1 = normal, 2–3 = more important.",
    s_analysis: "6 · Analysis", s_analysis_i: "Fine tuning. The defaults suit most houses.",
    lookback_days: "Days analysed", lookback_days_h: "How far back data is read (14–365).", night_start: "Night starts (hour)", night_start_h: "Rooms are analysed at night so sun, cooking and visitors do not disturb.", night_end: "Night ends (hour)", night_end_h: "",
    max_valid_room: "Ignore room values above (°C)", max_valid_room_h: "Higher values count as disturbance (sun, stove).",
    advice_repairs: "Show advice under Repairs", advice_repairs_h: "E.g. “room too cold in frost”. Single hints can be ignored under Repairs. Nothing is ever changed.",
    s_virtual: "7 · Virtual room sensor and automatic mode", s_virtual_i: "The virtual room sensor is the median of selected rooms; outliers are dropped. Optionally it can be written to your controller (“automatic”) – only if you explicitly enable it.",
    virtual_rooms: "Rooms for the virtual room sensor", virtual_write: "Write to the heating controller (automatic)",
    virtual_target: "Target entity", virtual_target_h: "Your controller's room temperature input, e.g. the remote room temperature (EMS-ESP: remotetemp).",
    virtual_stop_value: "Value when writing stops (optional, in the controller's unit)", virtual_stop_value_h: "Written once when writing is switched off or stops for lack of room data, so the controller does not keep a frozen value. EMS-ESP: −1 switches the remote sensor off (check your controller's documentation). Empty = write nothing.",
    virtual_accept: "I have read the warning and accept the risk",
    warning: "⚠️ In automatic mode the Heat Curve Advisor writes values into your heating controller. Wrong or missing values can cause rooms to cool down or overheat, more cycling or more stress on components (e.g. compressor, pump, backup heater). You enable this voluntarily, at your own risk and without warranty. The developers are not liable for damage to the heating system, building or other components, or for additional costs.",
    rules: "Built-in safeguards: values only between 15 and 26 °C · written at most every 5 minutes and only on change · a room sensor counts as alive while it reports (also an unchanged value) · if fewer than two rooms report a plausible value less than 2 hours old, writing stops and the stop value is sent · every write error appears under Settings → Repairs · switch off at any time with “Write virtual room temperature”.",
    status: "Status now", st_value: "Virtual room sensor", st_reported: "Last room report", st_written: "Last written", st_stop: "Stop value", st_off: "Automatic off – nothing is written.",
    s_backup: "8 · Backup of your heating settings", s_backup_i: "At installation the advisor saved all settings of your controller (original settings). They are never overwritten automatically. View, renew and restore them in the integration's settings menu – with preview and explicit confirmation.",
    backup_ts: "Saved on", open_options: "Open the integration's settings menu",
    s_remove: "9 · Remove the integration",
    s_remove_i: "Want to remove the Heat Curve Advisor? First decide what should happen to your heating settings. Automatic mode is switched off first.",
    rm_restore: "Restore the settings from before installation",
    rm_restore_h: "All saved original settings are written back to the controller after a preview and your confirmation.",
    rm_keep: "Keep everything as it is",
    rm_keep_h: "Nothing is changed on the heating – e.g. if you want to keep the optimised curve.",
    rm_preview: "This would be written back ({ts}):", rm_nothing: "All values already match the settings from before installation – nothing to restore.",
    rm_warning: "⚠️ This writes values into your heating controller. Check your heating afterwards. At your own risk and without warranty; only what is listed here is written – a value that changed meanwhile is skipped.",
    skip: { missing: "no longer exists", unavailable: "not reachable right now", invalid: "the saved value is not a number", unit_changed: "the unit has changed", out_of_range: "outside the allowed range", option_missing: "this option no longer exists", changed_since_preview: "has been changed meanwhile", virtual_target: "written by automatic mode, not a setting", already_set: "already has the original value" },
    rm_skipped: "Not possible:", rm_confirm: "Yes, write these values to my heating controller (at my own risk)",
    rm_apply: "Restore now", rm_back: "Back",
    rm_stop_failed: "Automatic mode could not be stopped cleanly. Please check the value on your controller – see Settings → Repairs.",
    rm_written: "Written back:", rm_failed: "Not written:",
    rm_kept: "Attention: {e} probably still holds the last virtual room temperature ({v}) because no stop value is set. Please check and reset it on your controller.",
    rm_done: "Done. To remove: Settings → Devices & services → Heat Curve Advisor → ⋮ → Delete. On deletion the integration also saves your original settings as a file in the configuration folder and lists them in a notification – deleting itself changes nothing on the heating.",
    rm_open: "Open the integration page (then \u201cDelete\u201d)",
    err: { required: "Required", unknown_entity: "Entity not found", wrong_type: "Wrong entity type", not_a_number: "Not a number", out_of_range: "Out of range", invalid: "Invalid", already_used: "Another entry already analyses this circuit", price_unit: "This unit is not a price per kWh, m³, litre or kg", curve_impossible: "This gives no valid curve: the warm point must be above the cold one, the flow when cold at least as high as when warm, and the design outdoor temperature at most 10 °C", no_statistics: "This sensor has no long-term statistics (state_class missing) and cannot be analysed", same_night: "Start and end of the night must differ", not_in_rooms: "A selected room is not in the room list", two_rooms: "Choose at least two rooms for writing", stop_out_of_range: "The target entity does not allow this value", accept_required: "Please confirm the warning", in_future: "This time is in the future", target_used: "Another entry already writes to this target" },
  },
};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const clone = (o) => JSON.parse(JSON.stringify(o));
const fill = (s, o) => s.replace(/\{(\w+)\}/g, (_, k) => o[k] ?? "");

export const SETTINGS_CSS = `
.sx p.intro{max-width:80ch}
.sx section{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px;margin:14px 0}
.sx h3{margin:0 0 6px;font-size:18px}
.sx .si{color:var(--mute);font-size:14px;margin:0 0 12px;max-width:90ch}
.sx .f{display:grid;grid-template-columns:minmax(0,260px) minmax(0,1fr);gap:4px 18px;padding:10px 0;border-top:1px solid var(--line)}
.sx .f label{font-weight:600;font-size:14px;padding-top:9px}
.sx .h{font-size:13px;color:var(--mute);margin-top:4px}
.sx .cur{font-size:13px;margin-top:4px}.sx .cur.bad{color:var(--warm)}
.sx input[type=text],.sx input[type=number],.sx input[type=datetime-local],.sx select{width:100%;font:inherit;font-size:16px;padding:9px 10px;border-radius:10px;border:1px solid var(--line);background:var(--bg);color:var(--ink);min-height:44px}
.sx input[type=checkbox]{width:20px;height:20px;accent-color:var(--warm);vertical-align:middle}
.sx .err{color:#d32f2f;font-size:13px;font-weight:600;margin-top:4px}
.sx .f.has-err input,.sx .f.has-err select{border-color:#d32f2f}
.sx .list{display:flex;flex-direction:column;gap:8px}
.sx .row{display:grid;grid-template-columns:minmax(0,1fr) 96px 80px 96px 112px;gap:8px;align-items:center}
.sx .row>:nth-child(n+2){text-align:center;justify-self:stretch}
.sx .row>:last-child{justify-self:end}
.sx .row.head>:last-child{visibility:hidden}
.sx .row.head{font-size:13px;color:var(--mute);font-weight:600}
.sx .chip{display:flex;justify-content:space-between;align-items:center;gap:8px;border:1px solid var(--line);border-radius:10px;padding:6px 10px}
.sx .addrow{display:flex;gap:8px;margin-top:6px}.sx .addrow input{flex:1}
.sx .small{font-size:13px;min-height:36px;padding:0 12px;margin:0}
.sx h4.sub{margin:18px 0 4px;font-size:15px}
.sx .warn{border-left:4px solid var(--warm);background:color-mix(in srgb,var(--warm) 8%,transparent);padding:10px 12px;border-radius:8px;font-size:14px;margin:8px 0}
.sx .rules{font-size:13px;color:var(--mute);margin:8px 0}
.sx .stat{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:14px}
.sx .choice{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin:8px 0}
.sx .choice button{text-align:left;display:block;padding:14px;border-radius:14px;border:1px solid var(--line);background:var(--bg);color:var(--ink);font:inherit;cursor:pointer;min-height:44px}
.sx .choice button b{display:block;margin-bottom:4px}.sx .choice button span{font-size:13px;color:var(--mute)}
.sx ul.chg{margin:6px 0 10px;padding-left:20px;font-size:14px}
.sx .savebar{position:sticky;bottom:0;display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 16px;margin-top:10px;background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:0 -4px 16px rgba(0,0,0,.12)}
.sx .savebar .msg{flex:1;font-size:14px}
.sx .row .h{overflow-wrap:anywhere}
@media(max-width:700px){.sx .f{grid-template-columns:minmax(0,1fr)}
.sx .row{grid-template-columns:repeat(3,minmax(0,1fr)) auto;row-gap:6px;padding-bottom:10px;border-bottom:1px solid var(--line)}
.sx .row>:first-child{grid-column:1/-1;text-align:left}
.sx .row.head{border-bottom:0;padding-bottom:0}.sx .row.head>:first-child{display:none}}
`;

export class HcaSettings {
  constructor(host, hass, entryId, onSaved) {
    this.host = host; this.hass = hass; this.entryId = entryId; this.onSaved = onSaved;
    this.t = T[(hass.language || "en").startsWith("de") ? "de" : "en"];
    this.cfg = null; this.draft = null; this.errors = {}; this.msg = "";
  }
  // While the entry reloads (after saving, switching automatic off) the server
  // does not know it for a moment: wait instead of failing.
  async call(type, data = {}) {
    for (let i = 0; ; i++) {
      try { return await this.hass.callWS({ type: `heat_curve_advisor/${type}`, entry_id: this.entryId, ...data }); }
      catch (err) { if (err?.code !== "not_found" || i >= 20) throw err; await new Promise((r) => setTimeout(r, 1000)); }
    }
  }
  fail(err) { return fill(this.t.failed, { e: err?.message || err?.error?.message || err?.code || String(err) }); }
  // Saved and edited settings have the same shape, so nothing looks "unsaved".
  adopt(config) {
    this.base = clone(config); // what the server had when this form was loaded
    this.cfg.config = { ...config, curve_params: config.curve_params || {}, curve_entities: config.curve_entities || {}, rooms: config.rooms || {} };
    this.draft = clone(this.cfg.config);
  }
  // Freshly loaded; the energy price in it belongs to this heat source.
  take(cfg) { this.cfg = cfg; this.priceSource = cfg.config.heat_source || "air_hp"; this.adopt(cfg.config); }
  async load() {
    this.take(await this.call("config"));
    this.render();
  }
  // A state as shown to the user: numbers with the decimal sign of the language.
  show(v) { const n = Number(v); return v === "" || v == null || !Number.isFinite(n) ? String(v ?? "") : n.toLocaleString(this.hass.language || "en", { maximumFractionDigits: 4 }); }
  // Text typed into "add" fields, but not added yet.
  get typed() { return ["#newflag", "#newroom"].map((x) => this.host.querySelector(x)?.value.trim() || ""); }
  get dirty() { return !!this.cfg && (JSON.stringify(this.draft) !== JSON.stringify(this.cfg.config) || this.typed.some(Boolean)); }
  ent(id) { for (const list of Object.values(this.cfg.entities)) { const e = list.find((x) => x.id === id); if (e) return e; }
    const s = this.hass.states?.[id]; // exists, but is in none of the lists
    return s ? { id, name: s.attributes?.friendly_name || id, state: s.state, unit: s.attributes?.unit_of_measurement, statistics: s.attributes?.state_class != null } : null;
  }

  current(kind, value) {
    const t = this.t, e = value ? this.ent(value) : null;
    // live values (switches, prices, power) need no long-term statistics
    const live = ["flag", "number", "curve", "price", "power"].includes(kind);
    return !value ? "" : !e ? `<div class="cur bad">${esc(t.notFound)}</div>` :
      `<div class="cur ${!live && !e.statistics ? "bad" : ""}">${esc(t.current)}: ${esc(e.name)} · ${esc(this.show(e.state))} ${esc(e.unit || "")}${live ? "" : " · " + esc(e.statistics ? t.stats : t.noStats)}</div>`;
  }
  picker(key, kind, value, opt = true) {
    const t = this.t;
    return `<input type="text" list="dl_${kind}" data-k="${esc(key)}" data-kind="${kind}" value="${esc(value || "")}" placeholder="${esc(opt ? t.none : t.pick)}" autocomplete="off"><div data-cur="${esc(key)}">${this.current(kind, value)}</div>`;
  }
  field(key, label, help, control) {
    const err = this.errors[key];
    return `<div class="f ${err ? "has-err" : ""}"><label>${esc(label)}</label><div>${control}${help ? `<div class="h">${esc(help)}</div>` : ""}${err ? `<div class="err" role="alert">${esc(this.t.err[err] || err)}</div>` : ""}</div></div>`;
  }
  // `req`: an emptied field is reported instead of replaced by a default.
  num(key, value, min, max, step, req = true) { return `<input type="number" data-k="${esc(key)}" data-num="1" ${req ? 'data-req="1"' : ""} value="${value ?? ""}" min="${min}" max="${max}" step="${step}">`; }

  render() {
    // Keep the focus when the form is drawn again.
    const root = this.host.getRootNode?.(), old = root?.activeElement, typed = this.typed;
    const inside = old && this.host.contains(old);
    const by = !inside ? null : old.dataset.k ? `[data-k="${CSS.escape(old.dataset.k)}"]` : old.dataset.delroom ? "#newroom" : old.dataset.delflag ? "#newflag" : old.id ? `#${CSS.escape(old.id)}` : null;
    this._draw();
    ["#newflag", "#newroom"].forEach((x, i) => { this.host.querySelector(x).value = typed[i]; });
    this.bar();
    if (!inside) return;
    let el = by && this.host.querySelector(by);
    if (!el || el.disabled) el = this.host.querySelector(".savebar .msg");
    el.focus({ preventScroll: true });
  }
  // The server's state of automatic mode (also while the form stays as it is).
  setStatus(mode) {
    this.status = mode;
    const box = this.host.querySelector("#vstat");
    if (box) box.innerHTML = this.statusView();
  }
  statusView() {
    const t = this.t, m = this.status || {};
    const dt = (v) => v ? new Date(v).toLocaleString(this.hass.language) : "–";
    return `<span>${esc(t.st_value)}</span><b>${m.virtual_value != null ? esc(this.show(m.virtual_value)) + " °C" : "–"}</b>
          <span>${esc(t.st_reported)}</span><b>${esc(dt(m.virtual_reported))}</b>
          <span>${esc(t.st_written)}</span><b>${m.writing ? (m.last_written != null ? esc(this.show(m.last_written)) : "–") : esc(t.st_off)}</b>
          <span>${esc(t.st_stop)}</span><b>${m.stop_value != null ? esc(this.show(m.stop_value)) : "–"}</b>`;
  }
  _draw() {
    const t = this.t, d = this.draft, c = this.cfg;
    const dl = Object.entries(c.entities).map(([k, list]) => `<datalist id="dl_${k}">${list.map((e) => `<option value="${esc(e.id)}">${esc(e.name)}</option>`).join("")}</datalist>`).join("");
    const info = c.curve_info[d.curve_model || "none"];
    const curveFields = [...info.adjustable.map((p) => {
      const [l, h] = t.params[p.key] || [p.key, ""];
      return this.field(`curve.${p.key}`, l, h, this.num(`curve_params.${p.key}`, d.curve_params[p.key] ?? p.default, p.min, p.max, p.step)) +
        this.field(`curve.${p.key}_entity`, t.entityFor, "", this.picker(`curve_entities.${p.key}`, "curve", d.curve_entities[p.key]));
    }), ...info.fixed.map((p) => { const [l, h] = t.params[p.key] || [p.key, ""]; return this.field(`curve.${p.key}`, l, h, this.num(`curve_params.${p.key}`, d.curve_params[p.key] ?? p.default, -40, 40, 0.5)); })].join("");
    const roomIds = Object.keys(d.rooms);
    const rooms = roomIds.map((id) => { const r = d.rooms[id], e = this.ent(id);
      return `<div class="row"><div><b>${esc(r.name)}</b><div class="h">${esc(id)}${e ? ` · ${esc(this.show(e.state))} ${esc(e.unit || "")}` : ""}</div>${["", ".target", ".weight"].map((x) => this.errors[`rooms.${id}${x}`]).filter(Boolean).map((x) => `<div class="err">${esc(t.err[x] || x)}</div>`).join("")}</div>
        <input type="number" data-room="${esc(id)}" data-f="target" aria-label="${esc(`${r.name}: ${t.target}`)}" value="${r.target ?? 21}" min="10" max="28" step="0.5">
        <select data-room="${esc(id)}" data-f="weight" aria-label="${esc(`${r.name}: ${t.weight}`)}">${[0, 1, 2, 3].map((w) => `<option ${Number(r.weight ?? 1) === w ? "selected" : ""}>${w}</option>`).join("")}</select>
        <label style="display:flex;justify-content:center"><input type="checkbox" data-room="${esc(id)}" data-f="extra_heat" aria-label="${esc(`${r.name}: ${t.extra}`)}" ${r.extra_heat ? "checked" : ""}></label>
        <button class="btn ghost small" data-delroom="${esc(id)}" aria-label="${esc(`${r.name}: ${t.remove}`)}">${esc(t.remove)}</button></div>`; }).join("");
    const flags = (d.flag_entities || []).map((id, i) => { const e = this.ent(id); return `<div class="chip"><span>${esc(e ? e.name : id)} <span class="h">${esc(id)} · ${esc(e ? e.state : t.notFound)}</span></span><button class="btn ghost small" data-delflag="${i}" aria-label="${esc(`${e ? e.name : id}: ${t.remove}`)}">${esc(t.remove)}</button>${this.errors[`flags.${i}`] ? `<div class="err">${esc(t.err[this.errors[`flags.${i}`]] || "")}</div>` : ""}</div>`; }).join("");
    const vset = new Set(d.virtual_rooms || []);
    const dt = (v) => v ? new Date(v).toLocaleString(this.hass.language) : "–";
    const source = d.heat_source || "air_hp", ep = c.energy_price;
    const epText = source !== this.priceSource ? "" : ep?.entity ? fill(t.ep_entity, { e: ep.entity }) : ep?.number != null ? fill(["air_hp", "ground_hp"].includes(source) ? t.ep_number : t.ep_number_unit, { n: this.show(ep.number) }) : t.ep_none;
    this.host.innerHTML = `<div class="sx">${dl}
      <p class="intro">${esc(t.intro)}</p>
      <section><h3>${esc(t.s_general)}</h3><p class="si">${esc(t.s_general_i)}</p>
        ${this.field("outdoor", t.outdoor, t.outdoor_h, this.picker("outdoor", "temperature", d.outdoor, false))}
        ${this.field("outdoor_damped", t.outdoor_damped, t.outdoor_damped_h, this.picker("outdoor_damped", "temperature", d.outdoor_damped))}
        ${this.field("data_from", t.data_from, t.data_from_h, `<input type="datetime-local" data-k="data_from" value="${esc((d.data_from || "").replace(" ", "T").slice(0, 16))}">`)}
      </section>
      <section><h3>${esc(t.s_circuit)}</h3><p class="si">${esc(t.s_circuit_i)}</p>
        ${this.field("heat_source", t.heat_source, t.heat_source_h, `<select data-k="heat_source">${(c.heat_sources || ["air_hp"]).map((x) => `<option value="${x}" ${(d.heat_source || "air_hp") === x ? "selected" : ""}>${esc(t.sources[x] || x)}</option>`).join("")}</select>`)}
        ${this.field("emitter", t.emitter, t.emitter_h, `<select data-k="emitter">${c.emitters.map((x) => `<option value="${x}" ${d.emitter === x ? "selected" : ""}>${esc(t.emitters[x] || x)}</option>`).join("")}</select>`)}
        ${this.field("flow_target", t.flow_target, t.flow_target_h, this.picker("flow_target", "temperature", d.flow_target, false))}
        ${this.field("flow_actual", t.flow_actual, t.flow_actual_h, this.picker("flow_actual", "temperature", d.flow_actual))}
        ${this.field("return_temp", t.return_temp, t.return_temp_h, this.picker("return_temp", "temperature", d.return_temp))}
        ${this.field("max_flow", t.max_flow, t.max_flow_h, this.num("max_flow", d.max_flow, 25, 80, 1))}
        ${this.field("design_outdoor", t.design_outdoor, t.design_outdoor_h, this.num("design_outdoor", d.design_outdoor ?? -10, -30, 5, 1))}
      </section>
      <section><h3>${esc(t.s_curve)}</h3><p class="si">${esc(t.s_curve_i)}</p>
        ${this.field("curve_model", t.curve_model, "", `<select data-k="curve_model" data-rerender="1">${c.curve_models.map((x) => `<option value="${x}" ${(d.curve_model || "none") === x ? "selected" : ""}>${esc(t.models[x] || x)}</option>`).join("")}</select>`)}
        ${curveFields}
      </section>
      <section><h3>${esc(t.s_energy)}</h3><p class="si">${esc(t.s_energy_i)}</p>
        ${["heat_heating", "elec_heating", "heat_dhw", "elec_dhw"].map((k) => this.field(k, t[k], t[k + "_h"], this.picker(k, "energy", d[k]))).join("")}
        ${this.field("flags", t.flags, t.flags_h, `<div class="list">${flags}</div><div class="addrow"><input type="text" list="dl_flag" id="newflag" aria-label="${esc(t.flags)}" placeholder="${esc(t.pick)}"><button class="btn ghost small" id="addflag">${esc(t.add)}</button></div>`)}
        ${this.field("compressor", t.compressor, t.compressor_h, this.picker("compressor", "flag", d.compressor))}
        ${this.field("sun", t.sun, t.sun_h, this.picker("sun", "sun", d.sun))}
        ${this.field("fuel", t.fuel, t.fuel_h, this.picker("fuel", "fuel", d.fuel))}
        ${this.field("fuel_factor", t.fuel_factor, t.fuel_factor_h, this.num("fuel_factor", d.fuel_factor, 0.001, 10000, "any", false))}
        ${this.field("fuel_efficiency", t.fuel_efficiency, t.fuel_efficiency_h, this.num("fuel_efficiency", d.fuel_efficiency, 0.5, 1.1, 0.01, false))}
        ${this.field("source_temp", t.source_temp, t.source_temp_h, this.picker("source_temp", "temperature", d.source_temp))}
        <h4 class="sub">${esc(t.costs_h4)}</h4>
        ${this.field("power", t.power, t.power_h, this.picker("power", "power", d.power))}
        ${this.field("price_source", t.price_source, `${t.price_source_h} ${epText}`, `<select data-k="price_source" data-rerender="1">${(c.price_sources || ["energy", "entity", "fixed", "none"]).map((x) => `<option value="${x}" ${(d.price_source || "energy") === x ? "selected" : ""}>${esc(t.price_sources[x] || x)}</option>`).join("")}</select>`)}
        ${(d.price_source || "energy") === "entity" ? this.field("price_entity", t.price_entity, t.price_entity_h, this.picker("price_entity", "price", d.price_entity, false)) : ""}
        ${(d.price_source || "energy") === "fixed" ? this.field("price_fixed", t.price_fixed, t.price_fixed_h, this.num("price_fixed", d.price_fixed, 0, 10000, "any", false)) : ""}
        ${this.field("fixed_costs", t.fixed_costs, t.fixed_costs_h, this.num("fixed_costs", d.fixed_costs, 0, 1000000, "any", false))}
        ${this.field("pv_share", t.pv_share, t.pv_share_h, `<input type="checkbox" data-k="pv_share" data-bool="1" ${d.pv_share !== false ? "checked" : ""}>`)}
      </section>
      <section><h3>${esc(t.s_rooms)}</h3><p class="si">${esc(t.s_rooms_i)}</p>
        <div class="list"><div class="row head"><span>${esc(t.room)}</span><span>${esc(t.target)}</span><span>${esc(t.weight)}</span><span>${esc(t.extra)}</span><span class="btn ghost small">${esc(t.remove)}</span></div>${rooms}</div>
        <div class="h">${esc(t.weight_h)}</div>${this.errors.rooms ? `<div class="err">${esc(t.err[this.errors.rooms])}</div>` : ""}
        <div class="addrow"><input type="text" list="dl_temperature" id="newroom" aria-label="${esc(t.s_rooms)}" placeholder="${esc(t.pick)}"><button class="btn ghost small" id="addroom">${esc(t.add)}</button></div>
      </section>
      <section><h3>${esc(t.s_analysis)}</h3><p class="si">${esc(t.s_analysis_i)}</p>
        ${this.field("lookback_days", t.lookback_days, t.lookback_days_h, this.num("lookback_days", d.lookback_days ?? 60, 14, 365, 1))}
        ${this.field("night_start", t.night_start, t.night_start_h, this.num("night_start", d.night_start ?? 23, 0, 23, 1))}
        ${this.field("night_end", t.night_end, t.night_end_h, this.num("night_end", d.night_end ?? 6, 0, 23, 1))}
        ${this.field("max_valid_room", t.max_valid_room, t.max_valid_room_h, this.num("max_valid_room", d.max_valid_room ?? 24, 20, 30, 0.5))}
        ${this.field("advice_repairs", t.advice_repairs, t.advice_repairs_h, `<input type="checkbox" data-k="advice_repairs" data-bool="1" ${d.advice_repairs !== false ? "checked" : ""}>`)}
      </section>
      <section><h3>${esc(t.s_virtual)}</h3><p class="si">${esc(t.s_virtual_i)}</p>
        ${this.field("virtual_rooms", t.virtual_rooms, "", roomIds.map((id) => `<label style="display:block;padding:4px 0"><input type="checkbox" data-vroom="${esc(id)}" ${vset.has(id) ? "checked" : ""}> ${esc(d.rooms[id].name)}</label>`).join(""))}
        <div class="warn">${esc(t.warning)}</div>
        ${this.field("virtual_write", t.virtual_write, "", `<input type="checkbox" data-k="virtual_write" data-bool="1" ${d.virtual_write ? "checked" : ""}>`)}
        ${this.field("virtual_target", t.virtual_target, t.virtual_target_h, this.picker("virtual_target", "number", d.virtual_target))}
        ${this.field("virtual_stop_value", t.virtual_stop_value, t.virtual_stop_value_h, this.num("virtual_stop_value", d.virtual_stop_value, -150, 150, "any", false))}
        ${this.field("virtual_accept_risk", t.virtual_accept, "", `<input type="checkbox" data-k="virtual_accept_risk" data-bool="1" ${d.virtual_accept_risk ? "checked" : ""}>`)}
        <p class="rules">${esc(t.rules)}</p>
        <h3 style="font-size:15px;margin-top:10px">${esc(t.status)}</h3>
        <div class="stat" id="vstat">${this.statusView()}</div>
      </section>
      <section><h3>${esc(t.s_backup)}</h3><p class="si">${esc(t.s_backup_i)}</p>
        <div class="stat"><span>${esc(t.backup_ts)}</span><b>${esc(dt(c.baseline_ts))}</b></div>
        <a class="btn ghost" href="/config/integrations/integration/heat_curve_advisor">${esc(t.open_options)}</a>
      </section>
      <section><h3>${esc(t.s_remove)}</h3><p class="si">${esc(t.s_remove_i)}</p><div id="rm">${this.removeView()}</div></section>
      <div class="savebar"><span class="msg" role="status" tabindex="-1" style="outline:none"></span>
        <button class="btn ghost small" id="discard">${esc(t.discard)}</button>
        <button class="btn small" id="save">${esc(t.save)}</button></div>
    </div>`;
    this.bind();
  }

  removeView() {
    const t = this.t, r = this.rm || { step: "start" };
    const list = (items, fn) => `<ul class="chg">${items.map(fn).join("")}</ul>`;
    const err = r.error ? `<div class="err" role="alert">${esc(r.error)}</div>` : "";
    if (r.step === "start") return `${err}<div class="choice"><button id="rmRestore"><b>${esc(t.rm_restore)}</b><span>${esc(t.rm_restore_h)}</span></button><button id="rmKeep"><b>${esc(t.rm_keep)}</b><span>${esc(t.rm_keep_h)}</span></button></div>`;
    if (r.step === "preview") {
      const p = r.preview, ts = p.baseline_ts ? new Date(p.baseline_ts).toLocaleString(this.hass.language) : "–";
      const skipped = Object.entries(p.skipped || {});
      return `${err}${p.actions.length ? `<p>${esc(t.rm_preview.replace("{ts}", ts))}</p>${list(p.actions, (a) => `<li>${esc(a.entity_id)}: ${esc(this.show(a.current))} → <b>${esc(this.show(a.baseline))}</b></li>`)}` : skipped.every(([, v]) => v === "virtual_target") ? `<p>${esc(t.rm_nothing)}</p>` : ""}
        ${skipped.length ? `<p class="h">${esc(t.rm_skipped)}</p>${list(skipped, ([k, v]) => `<li>${esc(k)}: ${esc(t.skip[v] || v)}</li>`)}` : ""}
        ${p.actions.length ? `<div class="warn">${esc(t.rm_warning)}</div><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="rmOk"> ${esc(t.rm_confirm)}</label>` : ""}
        <button class="btn ghost small" id="rmBack">${esc(t.rm_back)}</button>${p.actions.length ? `<button class="btn small" id="rmApply" disabled>${esc(t.rm_apply)}</button>` : `<button class="btn small" id="rmKeep">${esc(t.rm_keep)}</button>`}`;
    }
    const res = r.result;
    return `${res ? `${res.done.length ? `<p>${esc(t.rm_written)}</p>${list(res.done, (a) => `<li>${esc(a.entity_id)} → <b>${esc(this.show(a.baseline))}</b></li>`)}` : ""}${Object.keys({ ...res.skipped, ...res.failed }).length ? `<p class="h">${esc(t.rm_failed)}</p>${list(Object.entries({ ...res.skipped, ...res.failed }), ([k, v]) => `<li>${esc(k)}: ${esc(t.skip[v] || v)}</li>`)}` : ""}` : ""}
      ${this.stopFailed ? `<div class="warn">${esc(t.rm_stop_failed)}</div>` : this.kept ? `<div class="warn">${esc(fill(t.rm_kept, { e: this.kept.target, v: this.show(this.kept.value) }))}</div>` : ""}<p>${esc(t.rm_done)}</p><a class="btn" href="/config/integrations/integration/heat_curve_advisor">${esc(t.rm_open)}</a>`;
  }

  bindRemove() {
    const h = this.host, box = h.querySelector("#rm");
    const show = () => { // the form may have been drawn again meanwhile
      const box = this.host.querySelector("#rm"); if (!box) return;
      box.innerHTML = this.removeView(); this.bindRemove();
    };
    const stop = () => this.call("stop_automatic").then((res) => {
      // The server switched it off: a later "Save" must not switch it on again.
      for (const c of [this.cfg.config, this.draft, this.base]) if (c.virtual_write) c.virtual_write = false;
      const cb = h.querySelector('[data-k="virtual_write"]');
      if (cb) cb.checked = false;
      if (this.status) this.setStatus({ ...this.status, writing: false });
      this.stopFailed = !res.stopped; this.kept = res.kept;
    }).catch(() => { this.stopFailed = true; });
    const q = (id) => box.querySelector(id);
    const busy = () => box.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    if (q("#rmRestore")) q("#rmRestore").onclick = async () => {
      busy();
      await stop();
      try { this.rm = { step: "preview", preview: await this.call("restore_preview") }; }
      catch (err) { this.rm = { step: "start", error: this.fail(err) }; }
      show();
    };
    if (q("#rmKeep")) q("#rmKeep").onclick = async () => { busy(); await stop(); this.rm = { step: "done" }; show(); };
    if (q("#rmBack")) q("#rmBack").onclick = () => { this.rm = { step: "start" }; show(); };
    if (q("#rmOk")) q("#rmOk").onchange = (e) => { q("#rmApply").disabled = !e.target.checked; };
    if (q("#rmApply")) q("#rmApply").onclick = async () => {
      busy();
      try { this.rm = { step: "done", result: await this.call("restore_apply", { actions: this.rm.preview.actions }) }; }
      catch (err) { this.rm = { ...this.rm, error: this.fail(err) }; }
      show();
    };
  }

  bar() {
    const h = this.host, d = this.dirty || !!this.stale;
    h.querySelector("#save").disabled = !d; h.querySelector("#discard").disabled = !d;
    h.querySelector(".savebar .msg").textContent = this.msg || (this.typed.some(Boolean) ? this.t.notAdded : d ? this.t.unsaved : "");
  }
  set(path, value) {
    const [a, b] = path.split(".");
    if (b) { this.draft[a] = this.draft[a] || {}; if (value === null) delete this.draft[a][b]; else this.draft[a][b] = value; }
    else if (value === null) delete this.draft[a]; else this.draft[a] = value;
  }
  bind() {
    const h = this.host, t = this.t;
    this.bindRemove();
    // Labels belong to their control: read out, and a click on the text works.
    h.querySelectorAll(".f").forEach((f, i) => {
      const label = f.querySelector("label"), control = f.querySelector("[data-k]");
      if (!label || !control) return;
      control.id = `hf${i}`; label.htmlFor = control.id;
      const err = f.querySelector(".err");
      if (err) { err.id = `he${i}`; control.setAttribute("aria-describedby", err.id); control.setAttribute("aria-invalid", "true"); }
    });
    const redraw = () => { this.msg = ""; this.render(); };
    const bar = () => this.bar();
    ["#newflag", "#newroom"].forEach((x) => h.querySelector(x).addEventListener("input", () => { this.msg = ""; bar(); }));
    h.querySelectorAll("[data-k]").forEach((el) => {
      el.addEventListener("change", () => {
        let v = el.dataset.bool ? el.checked : el.value.trim();
        // Unreadable text ("20;5") comes as "": the server must refuse it.
        if (el.dataset.num) v = el.validity.badInput ? "?" : v === "" ? (el.dataset.req ? "" : null) : Number(v);
        else if (v === "") v = null;
        if (el.dataset.k === "data_from" && v) v = v.replace("T", " ") + ":00";
        this.set(el.dataset.k, v); this.msg = "";
        // Redrawing everything here would swallow the click that left the field.
        if (el.dataset.kind) h.querySelector(`[data-cur="${CSS.escape(el.dataset.k)}"]`).innerHTML = this.current(el.dataset.kind, v);
        if (el.dataset.rerender) this.render(); else bar();
      });
      // Typing already enables "Save", so its first click counts.
      el.addEventListener("input", () => { h.querySelector("#save").disabled = false; });
    });
    h.querySelectorAll("[data-room]").forEach((el) => el.addEventListener("change", () => {
      const r = this.draft.rooms[el.dataset.room], f = el.dataset.f;
      r[f] = f === "extra_heat" ? el.checked : el.validity.badInput ? "?" : Number(el.value); this.msg = ""; bar();
    }));
    h.querySelectorAll("[data-delroom]").forEach((el) => el.addEventListener("click", () => {
      delete this.draft.rooms[el.dataset.delroom];
      this.draft.virtual_rooms = (this.draft.virtual_rooms || []).filter((x) => x !== el.dataset.delroom); redraw();
    }));
    h.querySelectorAll("[data-vroom]").forEach((el) => el.addEventListener("change", () => {
      const s = new Set(this.draft.virtual_rooms || []); el.checked ? s.add(el.dataset.vroom) : s.delete(el.dataset.vroom);
      this.draft.virtual_rooms = [...s]; this.msg = ""; bar();
    }));
    h.querySelectorAll("[data-delflag]").forEach((el) => el.addEventListener("click", () => {
      this.draft.flag_entities.splice(Number(el.dataset.delflag), 1); this.errors = {}; redraw();
    }));
    const take = (id) => { const el = h.querySelector(id), v = el.value.trim(); el.value = ""; return v; };
    const addFlag = () => { const v = take("#newflag"); if (v && !(this.draft.flag_entities || []).includes(v)) this.draft.flag_entities = [...(this.draft.flag_entities || []), v]; };
    const addRoom = () => {
      const v = take("#newroom"); if (!v || this.draft.rooms[v]) return;
      const e = this.ent(v); this.draft.rooms[v] = { name: e ? e.name : v, target: 21, weight: 1, extra_heat: false };
    };
    h.querySelector("#addflag").onclick = () => { addFlag(); redraw(); };
    h.querySelector("#addroom").onclick = () => { addRoom(); redraw(); };
    h.querySelector("#discard").onclick = async () => {
      take("#newflag"); take("#newroom");
      if (this.stale) {
        try { this.take(await this.call("config")); this.stale = false; }
        catch (err) { this.msg = this.fail(err); this.bar(); return; }
      }
      this.draft = clone(this.cfg.config); this.errors = {}; this.msg = ""; this.render();
    };
    h.querySelector("#save").onclick = async () => {
      addFlag(); addRoom();
      // Rooms no longer in the list have no checkbox any more.
      if (this.draft.virtual_rooms) this.draft.virtual_rooms = this.draft.virtual_rooms.filter((x) => this.draft.rooms[x]);
      const focused = h.getRootNode().activeElement?.id === "save";
      h.firstElementChild.inert = true; // no edits while it is being saved
      // This takes the focus away: give it back, unless it is somewhere else now.
      const refocus = () => {
        const now = document.activeElement;
        if (focused && (!now || now === document.body || h.contains(h.getRootNode().activeElement))) (h.querySelector('[aria-invalid="true"]') || h.querySelector(".savebar .msg")).focus({ preventScroll: true });
      };
      let res;
      try { res = await this.call("update", { config: this.draft, base: this.base }); }
      catch (err) { this.msg = this.fail(err); this.render(); refocus(); return; }
      this.errors = res.errors || {};
      if (res.saved) { this.adopt(res.config || this.draft); this.msg = t.saved; this.render(); setTimeout(() => this.onSaved?.(), 3000); }
      else if (res.changed) { this.stale = true; this.msg = t.changed; this.render(); }
      else {
        this.msg = t.errorsFound; this.render();
        if (!h.querySelector(".err")) { this.msg += " " + Object.entries(this.errors).map(([k, v]) => `${k}: ${t.err[v] || v}`).join(", "); bar(); }
        h.querySelector(".has-err, .err")?.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      refocus();
    };
  }
}
