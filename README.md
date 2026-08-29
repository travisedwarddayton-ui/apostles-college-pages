# apostles-college-pages

LangGraph machine that generates one bespoke, grounded research brief per
Populi-powered Christian college (the 354 on the realtimedata.ai marquee) and
publishes them at `realtimedata.ai/colleges/<slug>`.

## Graph (per college)

research → extract_facts → synthesize+gate → render → ledger

- **research**: fetches the college's real website (homepage + up to 3 about/
  academics/programs pages). If the CRM has no website, a DDG discovery step
  finds it and verifies the landed page mentions the college's name tokens.
  Fail-closed: unreachable site → CRM-only facts, never invented content.
  Evidence cached in `evidence/<slug>.json`.
- **extract_facts** (Qwen on :8000): 8–14 facts, each with a verbatim quote that
  is string-verified against the fetched source before use. Unverifiable facts
  are dropped. CRM bedrock facts (tradition, Populi) always appended; estimated
  enrollment is never published.
- **synthesize+gate** (Qwen): positioning paragraph + 3–4 use cases; each must
  cite fact ids. A strict faithfulness judge rejects ungrounded claims and any
  invented Apostles capability (naming specific modern works in the library is
  banned). One refine pass; if fewer than 2 use cases survive → facts-only tier.
- **render**: brand-matched HTML page into
  `/mnt/projects/dev/realtimedata-site/public/colleges/<slug>.html`.

## Run

    .venv/bin/python run.py --all --concurrency 4    # idempotent, resumable
    .venv/bin/python ledger.py                       # status summary
    .venv/bin/python finalize_site.py                # /colleges index + sitemap + marquee links
    cd /mnt/projects/dev/realtimedata-site && firebase deploy --only hosting

The SQLite ledger (`ledger.sqlite`) is the source of truth; re-runs skip
colleges already `done`. Delete a row + its evidence file to force a rebuild.

Mongo source: `apostles_crm.prospects` in the `apostles-mongodb-1` container
(no published port — `config.mongo_uri()` resolves the bridge IP).
