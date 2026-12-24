<img src="docs/images/icon.png" alt="" width="96" align="right">

# Heat Curve Advisor (Heizkurven-Assistent)

[![Release](https://img.shields.io/github/v/release/Necrite82/heat-curve-advisor)](https://github.com/Necrite82/heat-curve-advisor/releases) [![Downloads](https://img.shields.io/github/downloads/Necrite82/heat-curve-advisor/total?label=Downloads)](https://github.com/Necrite82/heat-curve-advisor/releases)

> ⚠️ **Beta – use at your own risk.** Install via HACS/Marketplace as a custom repository (see below).
> 🇩🇪 [Deutsche Version](README.de.md)

A Home Assistant custom integration that analyses how well the **heating curve of your heating fits your house** – heat pump, gas/oil boiler, pellets or district heating – and tells you, in your manufacturer's own terms, what to change.

## Principles

- **Vendor-independent:** works with any weather-compensated heating whose values reach Home Assistant (EMS-ESP/Buderus/Bosch, Vaillant, Daikin, Viessmann, Panasonic, Stiebel Eltron, generic Modbus/MQTT …): air and ground source heat pumps, gas/oil condensing and non-condensing boilers, pellet/wood boilers, district heating. Hybrid systems: choose the main heat source for now. You only pick entities – with automatic suggestions.
- **Local only:** uses Home Assistant's long-term statistics. No cloud, no telemetry.
- **Advises, does not control:** by default nothing is written to your heating system. The only exception (a virtual room sensor) must be enabled explicitly by you.
- **Honest numbers:** every value shows its data basis and quality. Not enough data → no value instead of a guess.

## Features

- Building heat loss (kW/K), heating limit and design heat load at −10/−15/−20 °C
- Measured heating curve vs. configured curve
- Room analysis at night → bottleneck room, rooms with extra heat sources (e.g. wood stove) handled separately
- Recommendation: shift curve (parallel) or make it steeper – with reasoning and cost impact
- Efficiency: COP vs. outdoor temperature, cycling, flow/return spread, DHW share
- Multiple heating circuits (radiators, underfloor, mixed)
- Flexible metering concepts (separate meters, cascades, internal values) and tariffs
- Interactive sidebar panel with "what if" curve sliders

Planned: frost preview from the weather forecast, separate analysis of hybrid systems.

**Documentation:** [docs/documentation.md](docs/documentation.md) – setup and settings, data updates, entities, examples, known limitations, troubleshooting, removal.

**Quality:** the integration follows Home Assistant's [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/) up to Gold – status per rule in [quality_scale.yaml](custom_components/heat_curve_advisor/quality_scale.yaml).

See the original concept (German, historical): [docs/concept.de.md](docs/concept.de.md)

## Installation (beta)

1. HACS → three dots → *Custom repositories* → add this repository's URL, type *Integration*.
2. Install **Heat Curve Advisor**, restart Home Assistant.
3. *Settings → Devices & services → Add integration → Heat Curve Advisor*. Suggestions for your entities are pre-filled – please check them.

The first useful results need about one to two weeks of heating data (long-term statistics). Nothing is changed on your heating system.

### What it provides

- Sensors: building heat loss, heating limit, heat load at −10/−15/−20 °C, measured curve slope and flow at 0 °C, outdoor temperature at which the max. flow is reached, bottleneck room, recommendation (with parameters old/new, reasons and cost impact), hours of data
- **Sidebar page "Heat Curve Advisor"**: mode (advice only / writes automatically), recommendation with old → new values and reasons, interactive heating curve with "what if" sliders, rooms and building figures
- **Settings tab on the sidebar page** (admins): every setting explained in detail, entity search, validation before saving; automatic-mode status and safeguards shown
- **Guided removal**: before deleting, choose to restore the settings from before installation (preview + confirmation) or keep them; deleting saves the original settings as a file plus a notification and writes nothing new – only if automatic mode is still on, its stop value is written once (as on every stop), and the notification says so
- Curve changes are detected automatically; short-term overrides by automations (e.g. using PV surplus) are recognised and left out of the analysis. Optional start date for usable data.
- Buttons: "I changed the heating curve" (starts an observation period), "Recalculate now"
- Optional virtual room sensor; writing it to the controller only after explicit opt-in with risk acceptance, plus a switch to stop immediately
- Original settings saved once after installation (never overwritten automatically); restore them from the options menu after a preview and explicit confirmation
- **Energy & costs** on the sidebar page: now (kW, €/h with grid share), today (kWh heating / hot water, costs), average price of the last 7 days. The what-if sliders and the recommendation also show the estimated € per day and month. Price source of your choice: as in the Energy dashboard (default), your own entity or a fixed value; fixed monthly costs (standing charge, meter) in a separate field, never mixed into the kWh price. PV and battery energy can count as free (grid share from the Energy dashboard). Costs are booked **per finished hour with the price of that hour** and kept as a long-term statistic – a later price or supplier change never changes the past. New sensors: heating costs today, energy today.
- **Check the distribution:** if the curve fits on average but some rooms are too cool and others too warm, the recommendation names them – a matter of valves and thermostatic heads, not of the curve.
- With nights at similar outdoor temperatures a **parallel shift** can already be recommended; the learning view says what is still missing instead of showing 100 %.
- **Heat sources**: air/ground source heat pump, gas/oil condensing or non-condensing boiler, pellets/wood, district heating. Efficiency figures, the cost per K flow temperature (rule of thumb per heat source until own data exists), the usual flow/return spread (per heat source and emitter) and the hints follow the heat source. Boilers can use a fuel meter (m³, litres, kg or kWh) – the heat is then estimated and marked as such. Design outdoor temperature configurable.
- Boilers: seasonal efficiency (with heat meter), condensing check (share of heating hours with return below 55 °C). District heating: return temperature check. Ground source heat pumps: own cost per K from COP vs. flow − brine temperature
- **Efficiency**: daily COP over outdoor temperature (with chart), heating and hot water COP for the period, hot water share, flow/return spread, compressor starts per day and mean runtime (optional on/off entity)
- The cost of 1 K more flow temperature is taken from your own COP data (COP vs. lift) when it is good enough, otherwise a rule of thumb per heat source (2.5 % per K for heat pumps)
- Optional sun sensor (measured PV power, PV yield or irradiance): nights after sunny days count less in the room analysis
- **Advice under Repairs** (can be switched off, single hints can be ignored): max. flow reached before the design temperature, room too cold in frost, spread constantly low/high, curve higher than needed with possible saving
- Repairs for sensors without long-term statistics, anonymised diagnostics
- Curve models: Bosch/Buderus, Viessmann, Vaillant (approximation), two-point curves, unknown

## Contributing

This is a hobby project – answers may take a while. Issues with data from other manufacturers are very welcome; please use the issue templates. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GPL-3.0](LICENSE). Copies and modifications must remain open source under the same license.

## Disclaimer

Provided "as is", without warranty of any kind. Changing heating settings is your own decision and responsibility. The authors are not liable for damage to heating systems, buildings or other components, or for additional costs.
