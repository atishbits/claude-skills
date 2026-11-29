#!/usr/bin/env python3
"""Helpers every dsa-travel script shares: where the user's trips live, and
loading JSON. No network.

    python3 scripts/common.py --where [--root PATH]
"""
import argparse
import json
import os
import re
import sys

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_ENV = "TRAVEL_ROOT"
REFERENCES = os.path.join(SKILL_DIR, "references")


def resolve_root(arg=None):
    """--root, then $TRAVEL_ROOT, then the working directory. The skill's own
    folder is a root only if its data/ already exists (a checkout, where data/
    is gitignored): an installed plugin folder is replaced on update."""
    root = os.path.abspath(arg or os.environ.get(ROOT_ENV) or os.getcwd())
    if (os.path.realpath(root) == os.path.realpath(SKILL_DIR)
            and not os.path.isdir(os.path.join(root, "data"))):
        sys.exit(f"No working folder: {root} is the skill's own folder and has no data/. "
                 f"Pass --root with the folder that holds data/, or set ${ROOT_ENV}.")
    return root


def paths(root):
    data = os.path.join(root, "data")
    sd = os.path.join(data, "skill-data")
    return {
        "data": data,
        "raw": os.path.join(data, "raw"),
        "notes": os.path.join(data, "notes.md"),
        "skill_data": sd,
        "trips": os.path.join(sd, "trips"),
    }


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def slugify(text, limit=48):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:limit].rstrip("-") or "trip"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--where", action="store_true")
    ap.add_argument("--root")
    a = ap.parse_args(argv)
    if a.where:
        root = resolve_root(a.root)
        print(json.dumps({"root": root, **paths(root),
                          "exists": os.path.isdir(paths(root)["data"])}, indent=1))


if __name__ == "__main__":
    main()
