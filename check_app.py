"""End-to-end check of a running backend: catalogue -> person -> try-on -> results -> history.

Start the backend first (python run.py), then in a second terminal:
    python check_app.py --person me.jpg --garment hoodie.png --category tops

Works with PROVIDER=mock (no Kaggle needed) and PROVIDER=kaggle (real model).
"""
import argparse
import getpass
import os
import sys
import time
from pathlib import Path

import httpx

PASS, FAIL = "[PASS]", "[FAIL]"


for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass


def main():
    ap = argparse.ArgumentParser(description="Check that the app works end to end")
    ap.add_argument("--backend", default="http://127.0.0.1:8080")
    ap.add_argument("--person", required=True, help="photo of a person")
    ap.add_argument("--garment", required=True, help="photo of a clothing item")
    ap.add_argument("--category", default="tops", choices=["tops", "bottoms", "one-pieces"])
    ap.add_argument("--photo-type", default="model", choices=["model", "flat-lay"])
    ap.add_argument("--versions", type=int, default=1, choices=[1, 2, 3, 4])
    ap.add_argument("--out-dir", default="results")
    ap.add_argument("--password", default=os.getenv("STUDIO_PASSWORD", ""), help="the studio password")
    ap.add_argument("--cleanup", action="store_true", help="delete the test item, person and try-on afterwards")
    args = ap.parse_args()

    for p in (args.person, args.garment):
        if not Path(p).is_file():
            sys.exit(f"File not found: {p}")

    c = httpx.Client(base_url=args.backend.rstrip("/"), timeout=60)
    failures = 0

    def check(ok, label, detail=""):
        nonlocal failures
        print(f"{PASS if ok else FAIL} {label}" + (f": {detail}" if detail else ""))
        if not ok:
            failures += 1
        return ok

    # 1. log in, then health
    try:
        r = c.post("/api/login", json={"password": args.password or getpass.getpass("Studio password: ")})
        if r.status_code != 200:
            sys.exit(f"{FAIL} {r.json().get('detail')}")
        h = c.get("/api/health").json()
    except httpx.HTTPError as e:
        sys.exit(f"{FAIL} Can't reach the backend at {args.backend} ({e}). Is `python run.py` running?")
    check(h.get("backend") == "ok", "backend is running", f"version {h.get('version')}")
    model = h.get("model_server", {})
    model_ok = bool(model.get("reachable")) and model.get("key_ok", True)
    check(model_ok, f"model ({h.get('provider')}) is reachable",
          model.get("error") or model.get("model") or model.get("gpu") or "")
    if not model_ok:
        sys.exit("Fix the model connection first. For Kaggle: PUT /api/settings with the latest link and key.")

    # 2. catalogue
    with open(args.garment, "rb") as f:
        r = c.post("/api/catalogue", files={"image": (Path(args.garment).name, f)},
                   data={"name": "Check item", "category": args.category, "photo_type": args.photo_type})
    if not check(r.status_code == 201, "add a catalogue item", r.text[:200] if r.status_code != 201 else ""):
        sys.exit(1)
    item = r.json()
    listed = c.get("/api/catalogue", params={"category": args.category}).json()
    check(any(i["id"] == item["id"] for i in listed), "item shows up in the catalogue list")
    check(c.get(item["thumb_url"]).status_code == 200, "item thumbnail is served")

    # 3. person
    with open(args.person, "rb") as f:
        r = c.post("/api/people", files={"image": (Path(args.person).name, f)}, data={"name": "Check"})
    if not check(r.status_code == 201, "save a person", r.text[:200] if r.status_code != 201 else ""):
        sys.exit(1)
    person = r.json()

    # 4. try-on
    r = c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"], "versions": str(args.versions)})
    if not check(r.status_code == 202, "start a try-on", r.text[:200] if r.status_code != 202 else ""):
        sys.exit(1)
    job = r.json()
    print(f"       try-on {job['id']} started, waiting (the real model takes about 80s per version)...")
    t0, last = time.time(), None
    while True:
        job = c.get(f"/api/tryon/{job['id']}").json()
        label = f"{job['stage']}: {job['message']}"
        if label != last:
            print(f"       {time.time() - t0:5.0f}s  {label}")
            last = label
        if job["status"] in ("done", "error"):
            break
        if time.time() - t0 > 30 * 60:
            break
        time.sleep(2)
    if not check(job["status"] == "done", "try-on finished", job.get("error") or ""):
        sys.exit(1)
    check(len(job["results"]) == args.versions, f"got {args.versions} version(s)", f"got {len(job['results'])}")

    # 5. download results
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for res in job["results"]:
        for key, suffix in (("image_url", ""), ("plain_url", "_no-colour-fix")):
            if res.get(key):
                img = c.get(res[key])
                path = out_dir / f"{job['id']}_v{res['version']}{suffix}.jpg"
                path.write_bytes(img.content)
                check(img.status_code == 200 and len(img.content) > 1000, f"download version {res['version']}{suffix}",
                      str(path.resolve()))
    for n in job.get("notes", []):
        print(f"       note: {n}")

    # 6. history
    hist = c.get("/api/tryon", params={"limit": 5}).json()
    check(any(j["id"] == job["id"] for j in hist["items"]), "try-on shows up in history", f"{hist['total']} in total")
    fav = c.patch(f"/api/tryon/{job['id']}", json={"favorite": True}).json()
    check(fav.get("favorite") is True, "mark as favourite")

    if args.cleanup:
        check(c.delete(f"/api/tryon/{job['id']}").status_code == 204, "delete the try-on")
        check(c.delete(f"/api/catalogue/{item['id']}").status_code == 204, "delete the test item")
        check(c.delete(f"/api/people/{person['id']}").status_code == 200, "delete the test person")

    total = time.time() - t0
    print()
    if failures:
        sys.exit(f"{failures} check(s) failed.")
    print(f"All checks passed. Try-on took {total:.0f}s"
          f" (model {job.get('model')}, {job.get('precision')}). Results are in {out_dir.resolve()}")


if __name__ == "__main__":
    main()
