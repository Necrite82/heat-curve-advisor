<img src="docs/images/icon.png" alt="" width="96" align="right">

# Heat Curve Advisor (Heizkurven-Assistent)

> ⚠️ **Beta – use at your own risk.** Install via HACS/Marketplace as a custom repository (see below).
> 🇩🇪 [Deutsche Version](README.de.md)

A Home Assistant custom integration that analyses how well the **heating curve of your heat pump fits your house** – and tells you, in your manufacturer's own terms, what to change.

## Principles

- **Vendor-independent:** works with any heat pump that exposes its values in Home Assistant (EMS-ESP/Buderus/Bosch, Vaillant, Daikin, Viessmann, Panasonic, Stiebel Eltron, generic Modbus/MQTT …). You only pick entities – with automatic suggestions.
- **Local only:** uses Home Assistant's long-term statistics. No cloud, no telemetry.
- **Advises, does not control:** by default nothing is written to your heating system. The only exception (a virtual room sensor) must be enabled explicitly by you.
- **Honest numbers:** every value shows its data basis and quality. Not enough data → no value instead of a guess.

## Planned features

- Building heat loss (kW/K), heating limit and design heat load at −10/−15/−20 °C
- Measured heating curve vs. configured curve
- Room analysis at night → bottleneck room, rooms with extra heat sources (e.g. wood stove) handled separately
- Recommendation: shift curve (parallel) or make it steeper – with reasoning and cost impact
- Efficiency: COP vs. outdoor temperature, cycling, flow/return spread, DHW share
- Multiple heating circuits (radiators, underfloor, mixed)
- Flexible metering concepts (separate meters, cascades, internal values) and tariffs
- Frost preview from weather forecast
- Interactive sidebar panel with "what if" curve sliders

See the full concept (German): [docs/concept.de.md](docs/concept.de.md)

## Installation (beta)

1. HACS → three dots → *Custom repositories* → add this repository's URL, type *Integration*.
2. Install **Heat Curve Advisor**, restart Home Assistant.
3. *Settings → Devices & services → Add integration → Heat Curve Advisor*. Suggestions for your entities are pre-filled – please check them.

The first useful results need about one to two weeks of heating data (long-term statistics). Nothing is changed on your heating system.

### What version 0.1 provides

- Sensors: building heat loss, heating limit, heat load at −10/−15/−20 °C, measured curve slope and flow at 0 °C, outdoor temperature at which the max. flow is reached, bottleneck room, recommendation (with parameters old/new, reasons and cost impact), hours of data
- **Sidebar page "Heat Curve Advisor"**: mode (advice only / writes automatically), recommendation with old → new values and reasons, interactive heating curve with "what if" sliders, rooms and building figures
- **Settings tab on the sidebar page** (admins): every setting explained in detail, entity search, validation before saving; automatic-mode status and safeguards shown
- **Guided removal**: before deleting, choose to restore the settings from before installation (preview + confirmation) or keep them; deleting itself never writes to the heating and saves the original settings as a file plus a notification
- Curve changes are detected automatically; short-term overrides by automations (e.g. using PV surplus) are recognised and left out of the analysis. Optional start date for usable data.
- Buttons: "I changed the heating curve" (starts an observation period), "Recalculate now"
- Optional virtual room sensor; writing it to the controller only after explicit opt-in with risk acceptance, plus a switch to stop immediately
- Original settings saved once after installation (never overwritten automatically); restore them from the options menu after a preview and explicit confirmation
- Repairs for sensors without long-term statistics, anonymised diagnostics
- Curve models: Bosch/Buderus, Viessmann, Vaillant (approximation), two-point curves, unknown

## Contributing

This is a hobby project – answers may take a while. Issues with data from other manufacturers are very welcome; please use the issue templates. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GPL-3.0](LICENSE). Copies and modifications must remain open source under the same license.

## Disclaimer

Provided "as is", without warranty of any kind. Changing heating settings is your own decision and responsibility. The authors are not liable for damage to heating systems, buildings or other components, or for additional costs.
