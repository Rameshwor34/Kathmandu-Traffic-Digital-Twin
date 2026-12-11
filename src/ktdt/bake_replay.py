"""Bake SUMO outputs into the binary `.ktdt` replay format (directive §8.6, M16).

The format is defined in docs/protocol/REPLAY_FORMAT.md BEFORE this baker
is implemented (M16). Until then this module is an explicit stub: calling
it fails loudly rather than producing a non-format file.
"""

from __future__ import annotations

import argparse
from pathlib import Path


def bake(fcd_path: Path, signals_path: Path | None, out_path: Path) -> None:
    raise NotImplementedError(
        ".ktdt baking lands at M16 after docs/protocol/REPLAY_FORMAT.md; "
        f"refusing to bake {fcd_path} -> {out_path}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fcd")
    parser.add_argument("out")
    parser.add_argument("--signals", default=None)
    args = parser.parse_args(argv)
    bake(Path(args.fcd), Path(args.signals) if args.signals else None, Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
