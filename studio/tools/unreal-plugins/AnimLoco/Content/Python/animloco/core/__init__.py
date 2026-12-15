"""Core Python modules migrated from tools/anim-build and tools/anim-dump."""
import os
import sys

_CORE_DIR = os.path.dirname(os.path.abspath(__file__))
if _CORE_DIR not in sys.path:
    sys.path.append(_CORE_DIR)
