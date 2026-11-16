"""Timestamped, direction-labelled log. Records are kept even when echo is off."""

import sys
import time
from datetime import datetime

GRID_TO_PC = "grid → pc"
PC_TO_GRID = "pc → grid"
ENGINE = "engine"
SIM = "sim"


class Log:
    def __init__(self, echo=True, stream=None):
        self.echo = echo
        self.stream = stream or sys.stdout
        self.records = []  # (monotonic_time, label, text)

    def write(self, label, text):
        self.records.append((time.monotonic(), label, text))
        if self.echo:
            stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            print(f"{stamp} [{label}] {text}", file=self.stream, flush=True)

    def lines(self, label):
        """All texts logged under one label, in order."""
        return [text for _, lbl, text in self.records if lbl == label]
