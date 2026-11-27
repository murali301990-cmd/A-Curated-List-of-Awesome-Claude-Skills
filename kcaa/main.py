#!/usr/bin/env python3
"""MCP server entry point: ``python main.py [--project path/to/board.kicad_pro]``."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kcaa.server import main  # noqa: E402

if __name__ == "__main__":
    main()
