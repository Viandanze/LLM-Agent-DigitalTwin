#!/usr/bin/env python3
"""split_bundle.py — unpack day4_bundle.txt into src/webots_integration/.

The bundle is a plain concatenation:
    ===== FILE: name.py =====
    <file content>
Run from the repo root:  python split_bundle.py day4_bundle.txt
"""
import os
import re
import sys

BUNDLE = sys.argv[1] if len(sys.argv) > 1 else "day4_bundle.txt"
DST = os.path.join("src", "webots_integration")

def main():
    os.makedirs(DST, exist_ok=True)
    with open(BUNDLE, "r", encoding="utf-8") as f:
        text = f.read()
    pattern = re.compile(r"^===== FILE: (.+?) =====$", re.M)
    parts = pattern.split(text)
    # parts == [preamble, name1, content1, name2, content2, ...]
    if len(parts) < 3:
        print("no file markers found — aborting")
        sys.exit(1)
    written = []
    for i in range(1, len(parts) - 1, 2):
        name, content = parts[i].strip(), parts[i + 1]
        content = content.lstrip("\n")
        if not content.endswith("\n"):
            content += "\n"
        path = os.path.join(DST, name)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        written.append((path, len(content.encode("utf-8"))))
    for path, size in written:
        print(f"wrote {path} ({size} bytes)")
    print(f"done: {len(written)} files -> {DST}")

if __name__ == "__main__":
    main()

