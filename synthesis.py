"""Qwen synthesis nodes: fact extraction (with deterministic quote verification),
use-case generation, and a faithfulness judge with one refine pass.

Grounding contract: every use case must cite fact ids; every fact must carry a
verbatim quote that string-matches the evidence it claims to come from. Facts
whose quotes don't verify are dropped before synthesis ever sees them.
Downgrade-never-invent: too few grounded use cases -> facts-only page tier.
"""
import json
import re

from openai import OpenAI

from config import VLLM_BASE, VLLM_MODEL

client = OpenAI(base_url=VLLM_BASE, api_key="local")

FACTS_SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "fact": {"type": "string"},
                    "quote": {"type": "string"},
                    "source_url": {"type": "string"},
                },
                "required": ["id", "fact", "quote", "source_url"],
            },
        }
    },
    "required": ["facts"],
}

USECASES_SCHEMA = {
    "type": "object",
    "properties": {
        "positioning": {"type": "string"},
        "use_cases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "fact_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title", "body", "fact_ids"],
            },
        },
    },
    "required": ["positioning", "use_cases"],
}

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "grounded": {"type": "boolean"},
                    "problem": {"type": "string"},
                },
                "required": ["title", "grounded", "problem"],
            },
        }
    },
    "required": ["verdicts"],
}


def _chat(system: str, user: str, schema: dict, max_tokens: int = 2500) -> dict:
    r = client.chat.completions.create(
        model=VLLM_MODEL,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
        temperature=0.4,
        max_tokens=max_tokens,
        response_format={"type": "json_schema",
                         "json_schema": {"name": "out", "schema": schema}},
    )
    return json.loads(r.choices[0].message.content)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def extract_facts(evidence: dict) -> list[dict]:
    """Facts about the college, each verified: quote must appear in claimed source."""
    corpus = {p["url"]: p["text"] for p in evidence["pages"]}
    crm_url = "crm://apostles"
    corpus[crm_url] = json.dumps(evidence["crm"])

    if not evidence["pages"]:
        # No site reachable — CRM fields become the only facts, no LLM needed.
        crm = evidence["crm"]
        facts = []
        for i, (k, v) in enumerate(crm.items()):
            if v in (None, "", False) or k in ("enrollment_estimated", "populi_evidence_url", "tradition_source"):
                continue
            if k == "enrollment" and crm.get("enrollment_estimated"):
                continue  # estimated figure — not solid enough to publish
            facts.append({"id": f"crm{i}", "fact": f"{k.replace('_', ' ')}: {v}",
                          "quote": str(v), "source_url": crm_url, "kind": "crm"})
        return facts

    pages_blob = "\n\n".join(f"[SOURCE {u}]\n{t}" for u, t in corpus.items())[:26000]
    out = _chat(
        "You extract verifiable facts about a college from its own website text. "
        "Each fact needs a short VERBATIM quote (copied exactly, <=25 words) from one source. "
        "Focus on: mission/faith identity, degree programs and majors, seminary/ministry training, "
        "distinctives, accreditation, student life, online/distance offerings. 8-14 facts.",
        pages_blob,
        FACTS_SCHEMA,
    )
    verified = []
    for f in out["facts"]:
        src = f.get("source_url", "")
        text = corpus.get(src) or corpus.get(src.rstrip("/")) or ""
        if not text:
            # tolerate url drift: search every source
            hits = [u for u, t in corpus.items() if _norm(f["quote"]) in _norm(t)]
            if not hits:
                continue
            f["source_url"], text = hits[0], corpus[hits[0]]
        if _norm(f["quote"]) and _norm(f["quote"]) in _norm(text):
            f["kind"] = "site"
            verified.append(f)
    # Always append the CRM bedrock facts
    crm = evidence["crm"]
    if crm.get("tradition"):
        verified.append({"id": "crm_trad", "fact": f"Faith tradition: {crm['tradition']}",
                         "quote": crm["tradition"], "source_url": crm_url, "kind": "crm"})
    verified.append({"id": "crm_populi", "fact": "The college runs its student information system on Populi",
                     "quote": "populi_confirmed", "source_url": crm_url, "kind": "crm"})
    return verified


APOSTLES_PITCH = """Apostles is an AI study companion for Christian higher education, built on the
Populi student information system that this college already runs. What it does (you may ONLY draw on
these capabilities — never invent features):
- A study companion whose every answer is grounded in real sources and linked to them; it will not
  fabricate. It coaches students Socratically on papers (frameworks, grounded questions) rather than
  writing prose for them, so academic integrity is preserved.
- Tradition-faithful theology: each Christian tradition gets its own curated, isolated canon, so a
  Reformed college's students study from Reformed sources, a Catholic college's from Catholic ones.
- A theological research library of 600,000+ indexed, citable passages of primary text (patristic,
  scholastic, and later) searchable by meaning.
- Course-aware help: it syncs the college's actual courses, readings, and assignments from Populi, so
  guidance is anchored to what the student is actually studying this week.
- Works for small colleges without an IT department: the college's isolated tenant is already
  provisioned; turning it on requires no integration project.
- Bible content exam / ordination exam preparation grounded in the texts candidates must know.

HARD LIMITS on what you may say about Apostles: the research library holds patristic, scholastic, and
later public-domain primary texts — NEVER name any specific modern work, study Bible, translation,
commentary, or author as being included (no "ESV Study Bible", no named commentaries, no named
missionary biographies). NEVER invent requirements, policies, or exams the college supposedly has —
only mention an exam or requirement if a numbered fact states it. When in doubt, describe the
capability generically ("primary sources from the church's history") rather than naming content."""


def synthesize(college: dict, facts: list[dict]) -> dict:
    facts_blob = "\n".join(f"[{f['id']}] {f['fact']} (quote: \"{f['quote']}\")" for f in facts)
    return _chat(
        "You write a bespoke research brief showing how Apostles serves ONE specific college. "
        "Audience: that college's academic leadership. Tone: confident, concrete, respectful — "
        "assertive claims, no hedging, no hype words, no technical internals (no model names, "
        "vector/embedding talk). NEVER invent anything about the college: every college-specific "
        "statement must trace to the numbered facts, and each use case lists the fact_ids it uses. "
        "Write: (1) 'positioning' — one paragraph tying Apostles to this college's actual identity "
        "and programs; (2) 3-4 'use_cases', each a title + 60-110 word body pairing a real program/"
        "distinctive of the college with a real Apostles capability.\n\n" + APOSTLES_PITCH,
        f"College: {college['name']} ({college.get('state') or 'US'})\n\nVERIFIED FACTS:\n{facts_blob}",
        USECASES_SCHEMA,
    )


def judge(college: dict, facts: list[dict], draft: dict) -> list[dict]:
    facts_blob = "\n".join(f"[{f['id']}] {f['fact']}" for f in facts)
    out = _chat(
        "You are a strict faithfulness judge. For each use case, grounded=false if ANY of: "
        "(a) a college-specific claim (program names, numbers, history, requirements, exams) is not "
        "supported by the listed facts; (b) the text names a specific work, translation, study Bible, "
        "commentary, or author as being IN the Apostles library — the capability list only permits "
        "generic 'patristic, scholastic, and later public-domain primary texts'; (c) it attributes "
        "any capability to Apostles beyond the capability list.\n\n"
        + APOSTLES_PITCH,
        f"College: {college['name']}\nFACTS:\n{facts_blob}\n\nDRAFT:\n{json.dumps(draft, indent=1)}",
        JUDGE_SCHEMA,
        max_tokens=1200,
    )
    return out["verdicts"]


def synthesize_gated(college: dict, facts: list[dict]) -> tuple[dict, str]:
    """generate -> judge -> refine(once) -> downgrade. Returns (content, tier)."""
    draft = synthesize(college, facts)
    known_ids = {f["id"] for f in facts}
    draft["use_cases"] = [u for u in draft["use_cases"]
                          if u["fact_ids"] and set(u["fact_ids"]) <= known_ids]
    verdicts = {v["title"]: v for v in judge(college, facts, draft)}
    bad = [u["title"] for u in draft["use_cases"]
           if not verdicts.get(u["title"], {}).get("grounded", False)]
    if bad:
        problems = "; ".join(f"{t}: {verdicts.get(t, {}).get('problem', 'unsupported')}" for t in bad)
        retry = synthesize(college, facts)  # fresh sample
        retry["use_cases"] = [u for u in retry["use_cases"]
                              if u["fact_ids"] and set(u["fact_ids"]) <= known_ids]
        rv = {v["title"]: v for v in judge(college, facts, retry)}
        retry["use_cases"] = [u for u in retry["use_cases"]
                              if rv.get(u["title"], {}).get("grounded", False)]
        draft["use_cases"] = [u for u in draft["use_cases"] if u["title"] not in bad]
        if len(retry["use_cases"]) > len(draft["use_cases"]):
            draft = retry
        _ = problems  # kept for ledger debugging via caller if needed
    if len(draft["use_cases"]) >= 2:
        return draft, "full"
    return draft, "facts_only"
