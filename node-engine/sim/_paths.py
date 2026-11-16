"""Puts node-engine/ on sys.path so `python sim/<script>.py` can import the packages."""

import os
import sys

NODE_ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if NODE_ENGINE not in sys.path:
    sys.path.insert(0, NODE_ENGINE)
