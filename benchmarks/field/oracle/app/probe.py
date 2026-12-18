"""Run one parser input in a fresh interpreter, with the archived Django first."""
import json
from pathlib import Path
import sys

source = Path.cwd()
sys.path[:0] = [str(source), str(source.parent / "deps")]
from django.utils import dateparse

if Path(dateparse.__file__).resolve() != (source / "django/utils/dateparse.py").resolve():
    raise RuntimeError("Unexpected Django module")
function, argument = sys.argv[1:]
try:
    result = repr(getattr(dateparse, function)(argument))
except ValueError as exc:
    result = f"ValueError: {exc}"
print(json.dumps(result))
