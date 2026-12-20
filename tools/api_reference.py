"""Rewrite the skill's operation reference from the operations table (openfusion/registry.py).

    python tools/api_reference.py          rewrite skills/openfusion-modeling/references/api.md
    python tools/api_reference.py --print  print it instead

The tests fail when the file is out of date (test_registry.py).
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from openfusion import registry  # noqa: E402

if "--print" in sys.argv[1:]:
    print(registry.reference(), end="")
else:
    registry.REFERENCE_PATH.write_text(registry.reference(), encoding="utf-8")
    print(f"wrote {registry.REFERENCE_PATH}")
