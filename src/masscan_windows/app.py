"""Application entrypoint."""

from __future__ import annotations

from .bootstrap import ensure_runtime


def main() -> int:
    ensure_runtime()
    from .main_window import launch
    return launch()


if __name__ == "__main__":
    raise SystemExit(main())
