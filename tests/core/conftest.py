"""Make the HA-free analysis package importable as `analysis`."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[2] / "custom_components" / "heat_curve_advisor"))
