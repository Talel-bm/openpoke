"""Cost of each routing outcome (SPEC 5.1), set by the owner as an E&O proxy for a brokerage.

Pre-registered with the test split: unchanged after the `preregistered` tag.
"""

# outcome -> (cost when the action is reversible, cost when it is irreversible)
COST_MATRIX = {
    "correct_route": (0, 0),
    "correct_create": (0, 0),
    "correct_ask": (0, 0),
    "unnecessary_ask": (1, 1),
    "false_create": (2, 2),
    "missed": (3, 3),
    "guess_on_ambiguous": (3, 10),
    "wrong_reuse": (5, 20),
    "false_reuse": (5, 20),
}
