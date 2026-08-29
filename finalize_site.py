#!/usr/bin/env python3
"""Post-sweep site assembly (run after run.py --all):
  1. /colleges index page listing every published brief
  2. sitemap.xml with one <url> per brief
  3. homepage marquee: college names become links to their briefs

Idempotent — safe to re-run after any incremental sweep.
"""
import html
import re
import time

import ledger
from config import APEX, PAGES_DIR, SITE_ROOT
from run import load_colleges

INDEX_CSS = """
:root{--bg:#0b141c;--glass:rgba(243,236,221,.045);--glass-line:rgba(227,192,106,.16);
--cream:#f3ecdd;--cream-dim:#b9ac93;--cream-faint:#7d7361;--gold:#c2a04a;--gold-bright:#e3c06a;
--serif:'Fraunces','Iowan Old Style','Palatino Linotype',Georgia,serif;
--sans:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif}
*{box-sizing:border-box;margin:0}
body{background:var(--bg);color:var(--cream);font-family:var(--sans);line-height:1.6;font-size:15px}
a{color:inherit;text-decoration:none}
.wrap{max-width:1200px;margin:0 auto;padding:0 24px}
header{padding:22px 0;border-bottom:1px solid var(--glass-line)}
.brand{font-family:var(--serif);font-style:italic;font-size:20px}
.brand b{color:var(--gold-bright);font-weight:600}
h1{font-family:var(--serif);font-weight:600;font-size:clamp(28px,4vw,44px);margin:56px 0 10px}
h1 em{font-style:italic;color:var(--gold-bright)}
.sub{color:var(--cream-dim);margin-bottom:40px;max-width:64ch}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px;padding-bottom:80px}
.card{background:var(--glass);border:1px solid var(--glass-line);border-radius:14px;padding:16px 18px;transition:border-color .2s}
.card:hover{border-color:var(--gold-bright)}
.card .n{font-weight:600;font-size:14.5px}
.card .m{font-size:12px;color:var(--cream-faint);margin-top:4px}
"""


def build_index(rows: list[dict], meta: dict[str, dict]) -> None:
    cards = []
    for r in rows:
        m = meta.get(r["crm_id"], {})
        bits = " · ".join(x for x in (m.get("state"), m.get("tradition")) if x)
        cards.append(
            f'<a class="card" href="{APEX}/colleges/{r["slug"]}">'
            f'<div class="n">{html.escape(r["name"])}</div>'
            f'<div class="m">{html.escape(bits)}</div></a>'
        )
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Apostles — college research briefs</title>
<meta name="description" content="Bespoke research briefs on how Apostles serves each Populi-powered Christian college, university, and seminary.">
<link rel="canonical" href="{APEX}/colleges">
<style>{INDEX_CSS}</style></head><body>
<header><div class="wrap"><a class="brand" href="{APEX}/"><b>Apostles</b> · realtimedata.ai</a></div></header>
<div class="wrap">
<h1>Research briefs, <em>college by college</em></h1>
<p class="sub">Every Populi-powered Christian college, university, and seminary Apostles is ready for —
each with a bespoke brief researched from the institution's own public materials.</p>
<div class="grid">{"".join(cards)}</div>
</div></body></html>"""
    (PAGES_DIR / "index.html").write_text(page)


def build_sitemap(rows: list[dict]) -> None:
    today = time.strftime("%Y-%m-%d")
    urls = [f"""  <url>
    <loc>{APEX}/</loc>
    <lastmod>{today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>{APEX}/colleges</loc>
    <lastmod>{today}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.8</priority>
  </url>"""]
    urls += [f"""  <url>
    <loc>{APEX}/colleges/{r['slug']}</loc>
    <lastmod>{today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.6</priority>
  </url>""" for r in rows]
    (SITE_ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls) + "\n</urlset>\n"
    )


def linkify_marquee(rows: list[dict]) -> int:
    """Rebuild the three marquee tracks: names with a published brief become links."""
    by_name = {r["name"]: r["slug"] for r in rows}
    idx = SITE_ROOT / "index.html"
    src = idx.read_text()

    tracks = re.findall(r'(<div class="track(?: rev)?" data-mq>)(.*?)(</div>)', src)
    if len(tracks) != 3:
        raise RuntimeError(f"expected 3 marquee tracks, found {len(tracks)}")
    linked = 0
    for opener, body, closer in tracks:
        names = re.findall(r'<span class="item">(.*?)</span>', body)
        items = []
        for n in names:
            plain = html.unescape(n)
            slug = by_name.get(plain)
            if slug:
                items.append(f'<a class="item" href="/colleges/{slug}">{n}</a>')
                linked += 1
            else:
                items.append(f'<span class="item">{n}</span>')
        src = src.replace(opener + body + closer, opener + "".join(items) + closer, 1)

    # items are now links — keep the look, light up on hover
    if ".marquee.colleges a.item" not in src:
        src = src.replace(
            ".marquee.colleges .track.rev{animation-direction:reverse}",
            ".marquee.colleges .track.rev{animation-direction:reverse}\n"
            "  .marquee.colleges a.item{text-decoration:none;color:var(--cream-dim);transition:color .2s}\n"
            "  .marquee.colleges a.item:hover{color:var(--gold-bright)}",
        )
    idx.write_text(src)
    return linked


def main():
    rows = ledger.done_rows()
    meta = {c["crm_id"]: c for c in load_colleges()}
    build_index(rows, meta)
    build_sitemap(rows)
    linked = linkify_marquee(rows)
    print(f"index: {len(rows)} briefs | sitemap: {len(rows)+2} urls | marquee linked: {linked}")


if __name__ == "__main__":
    main()
