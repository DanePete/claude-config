"""Run the cutout pipeline over a Dropbox folder of product folders.

Usage: python dropbox_batch.py "/Path/To/_FINAL" [--first] [--only NAME] [--redo] [--dry-run] [--work DIR]

For each product folder directly under the root, every top-level JPG is cut out
and uploaded to <product>/Cutout/<same name>.png (transparent) and .jpg (on white).

A manifest (WORK/manifest.json) keeps two lists, because after a run every
processed folder has a Cutout folder and looks hand-made:
  handmade  folders that had a cutout folder before our first run: never touched,
            not even with --redo. Recorded on the first run against a root.
  ours      folders we uploaded to. Skipped by default; --redo re-processes them
            and replaces our files (overwrite). Combine with --only for one product.
Any other folder with a cutout folder is treated as hand-made and skipped.

Token: DROPBOX_ACCESS_TOKEN in the environment or ~/.config/product-cutout/keys.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import requests

HERE = Path(__file__).parent
KEYS = Path.home() / ".config" / "product-cutout" / "keys"
API, CONTENT = "https://api.dropboxapi.com/2", "https://content.dropboxapi.com/2"


def token() -> str:
    t = os.environ.get("DROPBOX_ACCESS_TOKEN")
    if not t and KEYS.exists():
        for line in KEYS.read_text().splitlines():
            if line.startswith("DROPBOX_ACCESS_TOKEN="):
                t = line.split("=", 1)[1].strip()
    if not t:
        sys.exit(f"no DROPBOX_ACCESS_TOKEN (env or {KEYS})")
    return t


class Dropbox:
    def __init__(self, tok: str) -> None:
        self.h = {"Authorization": f"Bearer {tok}"}

    def ls(self, path: str) -> list[dict]:
        r = requests.post(f"{API}/files/list_folder", headers=self.h, json={"path": path, "limit": 2000}, timeout=60)
        r.raise_for_status()
        d = r.json()
        out = d["entries"]
        while d.get("has_more"):
            d = requests.post(f"{API}/files/list_folder/continue", headers=self.h,
                              json={"cursor": d["cursor"]}, timeout=60).json()
            out += d["entries"]
        return out

    def download(self, path: str, dst: Path) -> None:
        r = requests.post(f"{CONTENT}/files/download", timeout=300,
                          headers={**self.h, "Dropbox-API-Arg": json.dumps({"path": path})})
        r.raise_for_status()
        dst.write_bytes(r.content)

    def upload(self, src: Path, path: str, overwrite: bool = False) -> str:
        # "add" never replaces; overwrite only for folders the manifest says are ours.
        arg = {"path": path, "mode": "overwrite" if overwrite else "add", "autorename": False, "mute": True}
        r = requests.post(f"{CONTENT}/files/upload", data=src.read_bytes(), timeout=600,
                          headers={**self.h, "Content-Type": "application/octet-stream",
                                   "Dropbox-API-Arg": json.dumps(arg)})
        if r.status_code == 409:
            return "exists, skipped"
        r.raise_for_status()
        return "uploaded"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--first", action="store_true", help="only the first eligible folder (test run)")
    ap.add_argument("--only", help="only this product folder")
    ap.add_argument("--redo", action="store_true", help="re-process folders we made and replace our files")
    ap.add_argument("--dry-run", action="store_true", help="process locally, upload nothing")
    ap.add_argument("--work", type=Path, default=Path.home() / ".cache" / "product-cutout" / "batch")
    a = ap.parse_args()
    db = Dropbox(token())
    folders = sorted((e for e in db.ls(a.root) if e[".tag"] == "folder"), key=lambda e: e["name"].lower())
    py = sys.executable
    a.work.mkdir(parents=True, exist_ok=True)
    mpath = a.work / "manifest.json"
    man = json.loads(mpath.read_text()) if mpath.exists() else {}
    if man.get("root") != a.root:
        # First run against this root: record which folders already have cutouts
        # (hand-made) before anything is uploaded.
        handmade = [f["name"] for f in folders
                    if any(e[".tag"] == "folder" and e["name"].lower().startswith("cutou") for e in db.ls(f["path_lower"]))]
        man = {"root": a.root, "handmade": handmade, "ours": []}
        mpath.write_text(json.dumps(man, indent=1))
        print(f"manifest: {len(handmade)} folders with hand-made cutouts recorded, never touched", flush=True)
    for f in folders:
        if a.only and f["name"] != a.only:
            continue
        if f["name"] in man["handmade"]:
            print(f"{f['name']}: hand-made cutouts, never touched", flush=True)
            continue
        ours = f["name"] in man["ours"]
        if ours and not a.redo:
            print(f"{f['name']}: ours, skipped (--redo to replace)", flush=True)
            continue
        entries = db.ls(f["path_lower"])
        if not ours and any(e[".tag"] == "folder" and e["name"].lower().startswith("cutou") for e in entries):
            print(f"{f['name']}: has a cutout folder we didn't make, treated as hand-made", flush=True)
            continue
        jpgs = [e for e in entries if e[".tag"] == "file" and e["name"].lower().endswith((".jpg", ".jpeg"))]
        if not jpgs:
            print(f"{f['name']}: no JPGs, skipped", flush=True)
            continue
        src, out = a.work / f["name"] / "in", a.work / f["name"] / "out"
        src.mkdir(parents=True, exist_ok=True)
        out.mkdir(parents=True, exist_ok=True)
        for e in jpgs:
            dst = src / e["name"]
            if not dst.exists():
                db.download(e["path_lower"], dst)
        print(f"{f['name']}: {len(jpgs)} image(s)", flush=True)
        subprocess.run([py, str(HERE / "cutout.py"), str(src), str(out), "--white",
                        "--dump-alpha", str(a.work / f["name"] / "alpha")], check=True)
        if not a.dry_run:
            for e in jpgs:
                stem = Path(e["name"]).stem
                for ext in (".png", ".jpg"):
                    p = out / f"{stem}{ext}"
                    if p.exists():
                        print(f"  {f['path_display']}/Cutout/{stem}{ext}: "
                              f"{db.upload(p, f['path_display'] + '/Cutout/' + stem + ext, overwrite=ours)}", flush=True)
            if f["name"] not in man["ours"]:
                man["ours"].append(f["name"])
                mpath.write_text(json.dumps(man, indent=1))
        if a.first:
            break


if __name__ == "__main__":
    main()
