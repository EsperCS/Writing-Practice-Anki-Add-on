"""Package writing_practice/ into dist/writing-practice-<version>.ankiaddon.

An .ankiaddon is a zip whose root is the add-on folder's *contents* (no top-level folder), and it must not
contain __pycache__ (AnkiWeb rejects it). user_files/ is excluded: it holds a user's API key and writings.
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "writing_practice")
SKIP_DIRS = {"__pycache__", "user_files"}

with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
    VERSION = f.read().strip()
OUT = os.path.join(ROOT, "dist", f"writing-practice-{VERSION}.ankiaddon")

os.makedirs(os.path.dirname(OUT), exist_ok=True)
names = []
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for folder, dirs, files in os.walk(SRC):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if name.endswith((".pyc", ".tmp")):
                continue
            path = os.path.join(folder, name)
            arc = os.path.relpath(path, SRC).replace(os.sep, "/")
            z.write(path, arc)
            names.append(arc)

# sanity checks AnkiWeb and a security-minded user would care about
assert "manifest.json" in names and "__init__.py" in names, names
assert not any(n.startswith(("writing_practice/", "user_files/")) or "__pycache__" in n for n in names), names
print(f"built {OUT} ({os.path.getsize(OUT)} bytes, {len(names)} files)", file=sys.stdout)
