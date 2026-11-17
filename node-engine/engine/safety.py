"""Release-all safety paths. A stuck cmd key is the worst bug this engine can have.

Every way out of the process releases every held key:
  normal exit / return   the caller's try/finally calls runner.close()
  Ctrl+C                 KeyboardInterrupt unwinds through that same finally
  uncaught exception     the finally runs; atexit runs as well
  SIGTERM / SIGHUP       the handler below releases, then exits (which runs
                         the finally blocks and atexit)
  panic command          runner.panic() (no exit)

runner.close() is idempotent, so it doesn't matter how many of these fire.
Nothing can catch SIGKILL or a power cut. If a key ever seems stuck, press
and release that key on the real keyboard to clear it.
"""

import atexit
import signal
import threading


def install(runner):
    atexit.register(runner.close)
    if threading.current_thread() is not threading.main_thread():
        return  # signal handlers can only be installed from the main thread

    def on_signal(signum, frame):
        runner.close()
        raise SystemExit(128 + signum)

    for name in ("SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, on_signal)
