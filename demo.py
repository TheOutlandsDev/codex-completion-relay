"""Review the completion contract offline using synthetic events."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from coordination import Coordinator


def require(condition, description):
    if not condition:
        raise SystemExit(f"FAIL: {description}")
    print(f"PASS: {description}")


def main():
    scope = ("example-owner", "example-host", "example-thread")
    with TemporaryDirectory(prefix="completion-relay-demo-") as directory:
        with closing(Coordinator(Path(directory) / "consent.db")) as coordinator:
            grant = coordinator.opt_in(scope, "turn-1", "task-2", now=0)
            require(
                coordinator.complete(scope, grant, "turn-1", "completed", now=1),
                "Successful opted-in completion: one simulated wake",
            )
            require(
                not coordinator.complete(scope, grant, "turn-1", "completed", now=2),
                "Replay of the same completion: zero additional wakes",
            )

            grant = coordinator.opt_in(scope, "turn-2", "task-3", now=3)
            coordinator.opt_out(scope)
            require(
                not coordinator.complete(scope, grant, "turn-2", "completed", now=4),
                "Opted out before delivery: zero wakes",
            )
    print("Simulation only. No Codex turn, hosted Dot wake, or network request.")


if __name__ == "__main__":
    main()
