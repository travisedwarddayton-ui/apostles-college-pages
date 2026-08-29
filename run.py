#!/usr/bin/env python3
"""Runner: pull the Christian Populi colleges from the CRM and run each through
the LangGraph. Idempotent — colleges already 'done' in the ledger are skipped.

Usage:
  run.py --slug arizona-christian-university   # one college
  run.py --limit 3                             # first N not-yet-done
  run.py --all [--concurrency 4]               # the full sweep
"""
import argparse
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from pymongo import MongoClient

import ledger
from config import is_christian, mongo_uri, slugify
from graph import build_graph


def load_colleges() -> list[dict]:
    c = MongoClient(mongo_uri(), serverSelectionTimeoutMS=8000)
    docs = list(c.apostles_crm.prospects.find({}))
    out, seen_slugs = [], set()
    for d in sorted(docs, key=lambda d: d.get("institution_name", "")):
        acad = d.get("academic", {}) or {}
        if not (d.get("populi", {}) or {}).get("confirmed"):
            continue
        if not is_christian(acad.get("tradition")):
            continue
        # website, else the origin of any research URL that is the college's own domain
        from urllib.parse import urlparse
        website = d.get("website")
        if not website:
            for src in (acad.get("tradition_source"), (d.get("populi", {}) or {}).get("evidence_url")):
                if src and src.startswith("http") and "populi" not in urlparse(src).netloc:
                    p = urlparse(src)
                    website = f"{p.scheme}://{p.netloc}"
                    break
        slug = slugify(d["institution_name"])
        while slug in seen_slugs:
            slug += "-" + (d.get("state") or "x").lower()
        seen_slugs.add(slug)
        out.append({
            "crm_id": d["_id"],
            "slug": slug,
            "name": d["institution_name"],
            "website": website,
            "state": d.get("state"),
            "tradition": acad.get("tradition"),
            "tradition_note": acad.get("tradition_note"),
            "tradition_source": acad.get("tradition_source"),
            "accreditor": acad.get("accreditor_raw"),
            "enrollment": acad.get("enrollment"),
            "enrollment_estimated": acad.get("enrollment_estimated"),
            "populi_evidence_url": (d.get("populi", {}) or {}).get("evidence_url"),
        })
    return out


def run_one(app, college: dict) -> str:
    ledger.upsert(college["crm_id"], slug=college["slug"], name=college["name"])
    try:
        final = app.invoke(college_state(college))
        return "done" if final.get("page_path") else "failed"
    except Exception as e:
        ledger.upsert(college["crm_id"], status="failed",
                      error=f"{type(e).__name__}: {e}")
        traceback.print_exc()
        return "failed"


def college_state(college: dict) -> dict:
    return {"college": college}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--concurrency", type=int, default=4)
    args = ap.parse_args()

    colleges = load_colleges()
    print(f"{len(colleges)} eligible colleges")
    if args.slug:
        todo = [c for c in colleges if c["slug"] == args.slug]
    else:
        todo = [c for c in colleges if ledger.status_of(c["crm_id"]) != "done"]
        if args.limit:
            todo = todo[: args.limit]
        elif not args.all:
            print("pass --slug, --limit or --all"); sys.exit(1)
    print(f"{len(todo)} to process")

    app = build_graph()
    ok = fail = 0
    with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        futs = {ex.submit(run_one, app, c): c for c in todo}
        for fut in as_completed(futs):
            c = futs[fut]
            r = fut.result()
            ok, fail = ok + (r == "done"), fail + (r != "done")
            print(f"[{ok+fail}/{len(todo)}] {r:6} {c['name']}", flush=True)
    print(f"\nfinished: {ok} done, {fail} failed")
    print(ledger.summary())


if __name__ == "__main__":
    main()
