"""Timestamped, direction-labelled log. Records are kept even when echo is off."""

import sys
import time
from collections import deque
from datetime import datetime

GRID_TO_PC = "grid → pc"
PC_TO_GRID = "pc → grid"
ENGINE = "engine"
SIM = "sim"
ACTION = "action"     # an action the engine is executing for real
DRY_RUN = "dry-run"   # an action the engine would execute (--dry-run)


class Log:
    def __init__(self, echo=True, stream=None, max_records=None):
        """max_records=None keeps everything (tests read the full history).
        Interactive and live runs pass a limit so a long session can't grow
        memory without bound; the oldest records are dropped first."""
        self.echo = echo
        self.stream = stream or sys.stdout
        # (monotonic_time, label, text)
        self.records = [] if max_records is None else deque(maxlen=max_records)

    def write(self, label, text):
        self.records.append((time.monotonic(), label, text))
        if self.echo:
            stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            print(f"{stamp} [{label}] {text}", file=self.stream, flush=True)

    def lines(self, label):
        """All texts logged under one label, in order."""
        return [text for _, lbl, text in self.records if lbl == label]
