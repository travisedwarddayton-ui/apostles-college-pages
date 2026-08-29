"""Research node: fetch the college's real website and extract text evidence.

Fail-closed: if the site is unreachable, we return only CRM-sourced evidence and
the page is built facts-only. We never invent site content.
"""
import json
import re
import time
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from config import EVIDENCE_DIR

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"}
LINK_HINTS = re.compile(
    r"about|academic|program|degree|mission|seminary|ministr|major|admission|distinctive|beliefs|faith",
    re.I,
)
MAX_SUBPAGES = 3
MAX_CHARS_PER_PAGE = 9000


def _clean_text(soup: BeautifulSoup) -> str:
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg", "form"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)
    return re.sub(r"\s{2,}", " ", text)[:MAX_CHARS_PER_PAGE]


def _fetch(client: httpx.Client, url: str) -> tuple[str, BeautifulSoup] | None:
    try:
        r = client.get(url, headers=UA, timeout=15, follow_redirects=True)
        if r.status_code != 200 or "text/html" not in r.headers.get("content-type", ""):
            return None
        soup = BeautifulSoup(r.text, "lxml")
        return _clean_text(soup), soup
    except Exception:
        return None


STOPWORDS = {"college", "university", "seminary", "school", "institute", "of", "the",
             "and", "for", "theological", "bible", "christian", "graduate", "studies"}
BAD_HOSTS = re.compile(r"populi|facebook|wikipedia|linkedin|instagram|youtube|niche\.com|collegefactual|schoolandcollegelistings|findglocal|yelp|mapquest|yellowpages|appily|unigo|cappex|petersons|usnews|twitter|x\.com", re.I)


def _name_tokens(name: str) -> set[str]:
    toks = {w for w in re.findall(r"[a-z]+", name.lower()) if w not in STOPWORDS and len(w) > 2}
    return toks or {w for w in re.findall(r"[a-z]+", name.lower()) if len(w) > 2}


_DDG_LOCK = __import__("threading").Lock()
_ddg_last = [0.0]


def _ddg_search(client: httpx.Client, query: str):
    """Politely spaced, one-retry DDG query. Returns result soup or None."""
    for attempt in (1, 2):
        with _DDG_LOCK:
            wait = 4.0 - (time.time() - _ddg_last[0])
            if wait > 0:
                time.sleep(wait)
            _ddg_last[0] = time.time()
        r = client.get("https://html.duckduckgo.com/html/", params={"q": query},
                       headers=UA, timeout=15, follow_redirects=True)
        soup = BeautifulSoup(r.text, "lxml")
        if r.status_code == 200 and soup.select("a.result__a[href]"):
            return soup
        time.sleep(20 * attempt)
    return None


def discover_website(client: httpx.Client, name: str) -> str | None:
    """DDG search for the college's own site; verified fail-closed: the landed page
    must mention the college's distinctive name tokens."""
    try:
        soup = _ddg_search(client, f'"{name}" official website')
        if soup is None:
            return None
        seen = set()
        for a in soup.select("a.result__a[href]")[:8]:
            href = a["href"]
            if "duckduckgo.com/l/" in href:  # DDG redirect wrapper
                from urllib.parse import parse_qs, unquote
                q = parse_qs(urlparse("https:" + href if href.startswith("//") else href).query)
                href = unquote(q.get("uddg", [""])[0])
            host = urlparse(href).netloc
            if not host or BAD_HOSTS.search(href) or host in seen:
                continue
            seen.add(host)
            fetched = _fetch(client, f"https://{host}/")
            if not fetched:
                continue
            text = fetched[0].lower()
            toks = _name_tokens(name)
            if sum(t in text for t in toks) >= max(1, len(toks) - 1):
                return f"https://{host}"
    except Exception:
        pass
    return None


def research(college: dict) -> dict:
    """Returns evidence dict; always includes CRM facts, site pages when reachable."""
    slug = college["slug"]
    cache = EVIDENCE_DIR / f"{slug}.json"
    if cache.exists():
        return json.loads(cache.read_text())

    evidence = {
        "crm": {
            "institution_name": college["name"],
            "state": college.get("state"),
            "tradition": college.get("tradition"),
            "tradition_note": college.get("tradition_note"),
            "tradition_source": college.get("tradition_source"),
            "accreditor": college.get("accreditor"),
            "enrollment": college.get("enrollment"),
            "enrollment_estimated": college.get("enrollment_estimated"),
            "populi_confirmed": True,
            "populi_evidence_url": college.get("populi_evidence_url"),
            "website": college.get("website"),
        },
        "pages": [],
        "fetched_at": time.strftime("%Y-%m-%d"),
    }

    with httpx.Client() as client:
        site = college.get("website")
        if not site:
            site = discover_website(client, college["name"])
            evidence["crm"]["website"] = site
            evidence["website_discovered"] = bool(site)
        if site:
            home = _fetch(client, site)
            if home:
                text, soup = home
                evidence["pages"].append({"url": site, "text": text})
                host = urlparse(site).netloc
                seen, picked = set(), []
                for a in soup.find_all("a", href=True):
                    href = urljoin(site, a["href"]).split("#")[0]
                    label = a.get_text(" ", strip=True)
                    if urlparse(href).netloc != host or href in seen:
                        continue
                    if LINK_HINTS.search(href) or LINK_HINTS.search(label or ""):
                        seen.add(href)
                        picked.append(href)
                    if len(picked) >= MAX_SUBPAGES:
                        break
                for url in picked:
                    sub = _fetch(client, url)
                    if sub:
                        evidence["pages"].append({"url": url, "text": sub[0]})

    cache.write_text(json.dumps(evidence, indent=1))
    return evidence
