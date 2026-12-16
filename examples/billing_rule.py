# Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.
"""A rule with a limit in it, decided for four invoices. Two of them cannot be decided, and the program says why."""
from certified_maths import compare

RULE = "An invoice over 5000 GBP needs a second approver."
INVOICES = [
    ("A-101", {"goods": "4200 GBP", "carriage": "950 GBP"}),
    ("A-102", {"goods": "4200 GBP", "carriage": "800 GBP"}),
    ("A-103", {"goods": "4200 GBP"}),                                   # the carriage has not arrived
    ("A-104", {"goods": "4200 GBP", "carriage": ("780", "820", "GBP")}),  # the carriage is an estimate
]

print(RULE)
for name, amounts in INVOICES:
    result = compare("goods + carriage", "over", "5000 GBP", values=amounts)
    if result.known == "exactly":
        action = "send to a second approver" if result.answer else "pay"
    else:
        action = "hold"
    print("%s: %s. %s" % (name, action, result.why))
