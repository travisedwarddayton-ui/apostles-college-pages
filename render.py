"""Render node: one bespoke brief page per college, in the realtimedata.ai brand."""
import html
import time

from config import APEX, DEMO_URL, PAGES_DIR

CSS = """
:root{
  --bg:#0b141c;--bg-2:#0e1922;--bg-3:#12202b;
  --glass:rgba(243,236,221,.045);--glass-2:rgba(243,236,221,.07);
  --glass-line:rgba(227,192,106,.16);--glass-line-2:rgba(227,192,106,.34);
  --cream:#f3ecdd;--cream-dim:#b9ac93;--cream-faint:#7d7361;
  --gold:#c2a04a;--gold-deep:#8f6a1c;--gold-bright:#e3c06a;--gold-glow:rgba(227,192,106,.55);
  --radius:20px;--maxw:960px;
  --serif:'Fraunces','Iowan Old Style','Palatino Linotype',Georgia,serif;
  --sans:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
}
*{box-sizing:border-box;margin:0}
body{background:var(--bg);color:var(--cream);font-family:var(--sans);line-height:1.7;font-size:16px}
a{color:var(--gold-bright);text-decoration:none}
.wrap{max-width:var(--maxw);margin:0 auto;padding:0 24px}
header{padding:22px 0;border-bottom:1px solid var(--glass-line)}
header .wrap{display:flex;justify-content:space-between;align-items:center}
.brand{font-family:var(--serif);font-style:italic;font-size:20px;color:var(--cream)}
.brand b{color:var(--gold-bright);font-weight:600}
.crumb{font-size:13px;color:var(--cream-dim)}
.hero{padding:72px 0 40px}
.kicker{font-size:11px;letter-spacing:.3em;text-transform:uppercase;color:var(--gold);margin-bottom:18px}
h1{font-family:var(--serif);font-weight:600;font-size:clamp(30px,4.6vw,52px);line-height:1.12;letter-spacing:-.015em}
h1 em{font-style:italic;color:var(--gold-bright)}
.lede{margin-top:22px;font-size:18px;color:var(--cream-dim);max-width:56ch}
.factbar{display:flex;flex-wrap:wrap;gap:10px;margin:34px 0 0}
.fact{background:var(--glass);border:1px solid var(--glass-line);border-radius:999px;padding:7px 16px;font-size:13px;color:var(--cream-dim)}
.fact b{color:var(--cream);font-weight:600}
section{padding:44px 0;border-top:1px solid var(--glass-line)}
h2{font-family:var(--serif);font-size:26px;font-weight:600;margin-bottom:8px}
.sec-sub{color:var(--cream-faint);font-size:14px;margin-bottom:26px}
.case{background:var(--glass);border:1px solid var(--glass-line);border-radius:var(--radius);padding:26px 28px;margin-bottom:16px}
.case h3{font-family:var(--serif);font-size:19px;font-weight:600;color:var(--gold-bright);margin-bottom:8px}
.case p{color:var(--cream-dim)}
.cta{display:flex;gap:14px;flex-wrap:wrap;margin-top:8px}
.btn{display:inline-block;padding:13px 26px;border-radius:999px;font-size:14px;font-weight:600}
.btn-primary{background:linear-gradient(90deg,var(--gold-deep),var(--gold-bright));color:#141414}
.btn-ghost{border:1px solid var(--glass-line-2);color:var(--cream)}
.sources{font-size:12.5px;color:var(--cream-faint)}
.sources a{color:var(--cream-faint);text-decoration:underline}
.sources li{margin-bottom:4px}
footer{padding:40px 0 56px;border-top:1px solid var(--glass-line);font-size:12.5px;color:var(--cream-faint)}
.disclaimer{margin-top:10px;font-style:italic}
@media(max-width:640px){.hero{padding:48px 0 32px}}
"""


def _facts_bar(college: dict) -> str:
    chips = []
    if college.get("state"):
        chips.append(f'<span class="fact"><b>{html.escape(college["state"])}</b></span>')
    if college.get("tradition"):
        chips.append(f'<span class="fact">Tradition: <b>{html.escape(college["tradition"])}</b></span>')
    if college.get("accreditor"):
        chips.append(f'<span class="fact">Accreditation: <b>{html.escape(str(college["accreditor"]))}</b></span>')
    if college.get("enrollment") and not college.get("enrollment_estimated"):
        chips.append(f'<span class="fact">Enrollment: <b>~{college["enrollment"]:,} students</b></span>')
    chips.append('<span class="fact">Student system: <b>Populi</b> ✓</span>')
    return "".join(chips)


def render_page(college: dict, content: dict, facts: list[dict], tier: str) -> str:
    name = html.escape(college["name"])
    cases = "".join(
        f'<div class="case"><h3>{html.escape(u["title"])}</h3><p>{html.escape(u["body"])}</p></div>'
        for u in content.get("use_cases", [])
    )
    site_sources = sorted({f["source_url"] for f in facts if f.get("kind") == "site"})
    sources_html = "".join(
        f'<li><a href="{html.escape(u)}" rel="nofollow noopener" target="_blank">{html.escape(u)}</a></li>'
        for u in site_sources
    )
    positioning = html.escape(content.get("positioning", ""))
    today = time.strftime("%B %Y")

    cases_section = f"""
  <section>
    <h2>Where Apostles fits at {name}</h2>
    <p class="sec-sub">Use cases drawn from the college's own published identity and programs.</p>
    {cases}
  </section>""" if cases else ""

    sources_section = f"""
  <section>
    <h2>Sources</h2>
    <p class="sec-sub">This brief was researched from {name}'s own public materials.</p>
    <ul class="sources">{sources_html}</ul>
  </section>""" if site_sources else ""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Apostles for {name} — grounded AI study companion</title>
<meta name="description" content="A research brief on how Apostles, the grounded AI study companion for Christian higher education, serves {name}.">
<link rel="canonical" href="{APEX}/colleges/{college['slug']}">
<style>{CSS}</style>
</head>
<body>
<header><div class="wrap">
  <a class="brand" href="{APEX}/"><b>Apostles</b> · realtimedata.ai</a>
  <span class="crumb"><a href="{APEX}/colleges">All colleges</a></span>
</div></header>

<div class="wrap">
  <div class="hero">
    <div class="kicker">Research brief · {today}</div>
    <h1>Apostles at <em>{name}</em></h1>
    <p class="lede">{positioning}</p>
    <div class="factbar">{_facts_bar(college)}</div>
  </div>
{cases_section}
  <section>
    <h2>Ready on day one</h2>
    <p class="sec-sub">No integration project required.</p>
    <p style="color:var(--cream-dim);max-width:62ch">{name} runs on Populi, and its isolated Apostles tenant is
    already provisioned. Every answer the companion gives is grounded in real sources and linked to them —
    including a theological research library of more than 600,000 citable passages of primary text — and on
    written work it coaches students Socratically instead of writing for them.</p>
    <div class="cta" style="margin-top:26px">
      <a class="btn btn-primary" href="{DEMO_URL}" target="_blank" rel="noopener">Open the live demo →</a>
      <a class="btn btn-ghost" href="{APEX}/#contact">Talk to us</a>
    </div>
  </section>
{sources_section}
</div>

<footer><div class="wrap">
  © {time.strftime("%Y")} RealTimeData.ai — Apostles.
  <div class="disclaimer">Independent research brief. Apostles is not affiliated with, or endorsed by, {name}.
  College facts were drawn from public materials in {today}; corrections welcome.</div>
</div></footer>
</body>
</html>"""


def write_page(college: dict, page_html: str) -> str:
    path = PAGES_DIR / f"{college['slug']}.html"
    path.write_text(page_html)
    return str(path)
