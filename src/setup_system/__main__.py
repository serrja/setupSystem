"""Start the CLI and report startup failures even with an incomplete installation."""

import sys


def main() -> None:
    try:
        from setup_system.entrypoint import main as launch
    except Exception as failure:
        from setup_system.startup_report import render_startup_failure

        print(render_startup_failure(failure), file=sys.stderr)
        raise SystemExit(1) from None
    launch()


if __name__ == "__main__":
    main()
