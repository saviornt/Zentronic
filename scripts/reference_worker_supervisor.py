"""Supervise a reference worker with a finite restart budget and bounded backoff."""

import argparse
import signal
import subprocess  # noqa: S404 - runs the fixed reference worker entry point
import sys
from threading import Event
from types import FrameType


def main() -> None:
    """Supervise the reference worker until clean exit, shutdown or budget exhaustion.

    Retry failed exits with bounded exponential backoff. Terminate the child
    on shutdown and escalate to a kill if its wait times out.

    Raises:
        SystemExit: If arguments are invalid or the restart budget is exhausted.
        OSError: If the worker process cannot be started.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-restarts", type=int, default=4)
    parser.add_argument("--initial-delay", type=float, default=1)
    parser.add_argument("--max-delay", type=float, default=8)
    args = parser.parse_args()
    if not 0 <= args.max_restarts <= 10 or not 0.1 <= args.initial_delay <= args.max_delay <= 60:
        parser.error("Use 0–10 restarts and delays between 0.1 and 60 seconds")

    stop = Event()
    child: subprocess.Popen[bytes] | None = None

    def request_stop(signum: int, frame: FrameType | None) -> None:
        stop.set()
        if child is not None and child.poll() is None:
            child.terminate()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    for attempt in range(args.max_restarts + 1):
        if stop.is_set():
            return
        child = subprocess.Popen(  # noqa: S603 - fixed interpreter and module
            [sys.executable, "-m", "zentronic.worker_main"],
            stdout=sys.stderr,
        )
        print(f"worker_pid={child.pid}", flush=True)
        if stop.is_set():
            child.terminate()
        while child.poll() is None:
            if stop.wait(timeout=0.1):
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                return
        if child.returncode == 0 or stop.is_set():
            return
        if attempt == args.max_restarts:
            raise SystemExit(1)
        delay = min(args.max_delay, args.initial_delay * 2**attempt)
        print(f"worker_restart_delay_seconds={delay:g}", flush=True)
        if stop.wait(timeout=delay):
            return


if __name__ == "__main__":
    main()
