# Manufacturer profiles

Each profile (JSON) will describe, for one Home Assistant integration / heat pump family:

- entity name patterns for automatic suggestions during setup,
- the manufacturer's heating curve model (e.g. design temperature + offset, slope + level, curve number, support points) and allowed ranges,
- optional status entities (DHW, defrost, compressor, backup heater) used to filter data.

The format will be defined together with the first code. Contributions via the "Manufacturer profile" issue template.
