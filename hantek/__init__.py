"""hantek/__init__.py"""
from .reader import (Hantek1008, HantekConnectionError,
                     VSCALE_FACTORS, BURST_NS_PER_DIV, ROLL_RATE_TO_ID, NUM_CHANNELS)

__all__ = ["Hantek1008", "HantekConnectionError",
           "VSCALE_FACTORS", "BURST_NS_PER_DIV", "ROLL_RATE_TO_ID", "NUM_CHANNELS"]
