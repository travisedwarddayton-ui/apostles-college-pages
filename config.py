"""Shared config for the apostles-college-pages LangGraph pipeline."""
import pathlib
import re
import subprocess

HERE = pathlib.Path(__file__).parent
EVIDENCE_DIR = HERE / "evidence"
EVIDENCE_DIR.mkdir(exist_ok=True)
LEDGER_DB = HERE / "ledger.sqlite"

SITE_ROOT = pathlib.Path("/mnt/projects/dev/realtimedata-site/public")
PAGES_DIR = SITE_ROOT / "colleges"
PAGES_DIR.mkdir(exist_ok=True)

VLLM_BASE = "http://localhost:8000/v1"
VLLM_MODEL = "qwen3-30b"

MONGO_DB = "apostles_crm"

# Christian-tradition filter — must stay in sync with the marquee on index.html
EXCLUDE_TRADITIONS = [
    re.compile(p) for p in (
        r"^Secular", r"^Islamic", r"^Jewish$", r"^Buddhist", r"^Unitarian",
        r"^Jewish/Islamic", r"^Pagan", r"^Hindu", r"^Taoist", r"^Unknown",
    )
]

DEMO_URL = "https://apostles.realtimedata.ai"
APEX = "https://realtimedata.ai"


def mongo_uri() -> str:
    """Container has no published port; resolve its bridge IP at call time."""
    ip = subprocess.run(
        ["sudo", "docker", "inspect", "apostles-mongodb-1", "-f",
         "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if not ip:
        raise RuntimeError("apostles-mongodb-1 has no bridge IP — is it running?")
    return f"mongodb://{ip}:27017"


def is_christian(tradition: str | None) -> bool:
    t = tradition or "Unknown"
    return not any(r.search(t) for r in EXCLUDE_TRADITIONS)


def slugify(name: str) -> str:
    s = name.lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[’']", "", s)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:80]
