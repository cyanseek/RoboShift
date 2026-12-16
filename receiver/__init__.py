"""A physical single-item receiving dock with an RGB-only inspection action."""
from .station import Receiver
from .vision import inspect_rgb

__all__ = ["Receiver", "inspect_rgb"]

