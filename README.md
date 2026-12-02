# Heat Curve Advisor (Heizkurven-Assistent)

> ⚠️ **Beta – early development. Use at your own risk.** There is no working release yet.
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

## Installation

Not yet available. Once the first beta is released it can be added to HACS as a custom repository.

## Contributing

This is a hobby project – answers may take a while. Issues with data from other manufacturers are very welcome; please use the issue templates. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GPL-3.0](LICENSE). Copies and modifications must remain open source under the same license.

## Disclaimer

Provided "as is", without warranty of any kind. Changing heating settings is your own decision and responsibility. The authors are not liable for damage to heating systems, buildings or other components, or for additional costs.
