# Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.
"""The energy an electric van has left after a round, over every speed and every load in a range."""
from certified_maths import compare, worst_case

# The van uses 0.12 kWh for each km, and 0.00002 kWh more for each km and kg of load.
LEFT = "battery - distance * (base + extra * load)"
FIXED = {"battery": "60 kWh", "base": "0.12 kWh/km", "extra": "0.00002 kWh/km/kg"}

left = worst_case(LEFT, {"distance": ("180", "240", "km"), "load": ("0", "900", "kg")}, fixed=FIXED)
print(left.why)

# The rule of the depot: at least a fifth of the battery is left, whatever the round and the load.
print(compare("left", "at least", "60 kWh / 5", values={"left": (str(left.answer), left.unit)}).why)
