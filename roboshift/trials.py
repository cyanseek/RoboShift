"""One pass per operator. The server reveals neither scenario names nor scores."""
from .scenarios import suite

TRIALS = (("swap", 5), ("twin-jam", 8), ("second-shift", 9),
          ("round-and-stage", 15), ("twin-ready", 8))


def jobs():
    return [suite(layout)[name] for name, layout in TRIALS]
