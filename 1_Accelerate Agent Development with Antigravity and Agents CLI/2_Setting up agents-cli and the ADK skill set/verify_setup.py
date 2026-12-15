"""Environment, authentication, and ADK skill-set verification helper.

Spec source: specs/setup-and-skills.md
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

REQUIRED_SKILLS = (
    "google-agents-cli-workflow",
    "google-agents-cli-adk-code",
    "google-agents-cli-scaffold",
    "google-agents-cli-eval",
    "google-agents-cli-deploy",
    "google-agents-cli-observability",
    "google-agents-cli-publish",
)

PHASE_SKILLS = {
    "scaffold": ("google-agents-cli-workflow", "google-agents-cli-scaffold"),
    "code": ("google-agents-cli-workflow", "google-agents-cli-adk-code"),
    "eval": ("google-agents-cli-workflow", "google-agents-cli-eval"),
    "deploy": ("google-agents-cli-workflow", "google-agents-cli-deploy"),
    "observability": ("google-agents-cli-workflow", "google-agents-cli-observability"),
    "publish": ("google-agents-cli-workflow", "google-agents-cli-publish"),
}

_SEMVER_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
_PLACEHOLDER_KEYS = {"", "your-key-here", "your-gemini-api-key-here"}


def skills_for_phase(phase: str) -> tuple[str, ...]:
    """Return only the workflow skill plus the skill needed for the given build phase."""
    key = phase.strip().lower()
    if key not in PHASE_SKILLS:
        valid = ", ".join(sorted(PHASE_SKILLS))
        raise ValueError(f"Unknown build phase '{phase}'. Expected one of: {valid}")
    return PHASE_SKILLS[key]


def parse_semver(version_text: str) -> tuple[int, int, int] | None:
    """Extract (major, minor, patch) from a CLI version output string."""
    match = _SEMVER_RE.search(version_text)
    if not match:
        return None
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch or 0)


def check_skills_dir(skills_dir: Path) -> dict[str, Any]:
    """Verify all 7 agents-cli skills exist under ~/.agents/skills/."""
    if not skills_dir.exists():
        return {"ok": False, "present": [], "missing": list(REQUIRED_SKILLS)}

    present = [name for name in REQUIRED_SKILLS if (skills_dir / name).is_dir()]
    missing = [name for name in REQUIRED_SKILLS if name not in present]
    return {"ok": len(missing) == 0, "present": present, "missing": missing}


def check_auth(env: Mapping[str, str], adc_file: Path) -> dict[str, Any]:
    """Verify either Google Cloud ADC credentials or GOOGLE_API_KEY fallback is configured."""
    api_key = env.get("GOOGLE_API_KEY", "").strip()
    has_api_key = api_key not in _PLACEHOLDER_KEYS
    has_adc = adc_file.is_file()

    method = "gcloud_adc" if has_adc else ("api_key" if has_api_key else None)
    return {
        "ok": has_adc or has_api_key,
        "method": method,
        "has_adc": has_adc,
        "has_api_key": has_api_key,
    }


def _probe_version(binary: str, args: list[str], min_version: tuple[int, int, int] | None = None) -> dict[str, Any]:
    """Check if a CLI binary exists on PATH and optionally validate its minimum version."""
    path = shutil.which(binary)
    if not path:
        return {"ok": False, "path": None, "version": None}

    try:
        proc = subprocess.run([path, *args], capture_output=True, text=True, timeout=5, check=False)
        raw = (proc.stdout or proc.stderr).strip()
    except OSError:
        return {"ok": False, "path": path, "version": None}

    parsed = parse_semver(raw)
    version_ok = True if min_version is None else (parsed is not None and parsed >= min_version)
    return {"ok": proc.returncode == 0 and version_ok, "path": path, "version": raw}


def default_adc_path() -> Path:
    """Return the standard gcloud Application Default Credentials file path."""
    appdata = os.environ.get("APPDATA")
    if sys.platform == "win32" and appdata:
        return Path(appdata) / "gcloud" / "application_default_credentials.json"
    return Path.home() / ".config" / "gcloud" / "application_default_credentials.json"


def evaluate_environment(
    prereqs: dict[str, dict[str, Any]],
    skills: dict[str, Any],
    auth: dict[str, Any],
) -> dict[str, Any]:
    """Aggregate prerequisite, skill, and auth checks into READY or INCOMPLETE with fixes."""
    remediations: list[str] = []

    if not prereqs["python"]["ok"]:
        remediations.append("Install Python 3.11+.")
    if not prereqs["uv"]["ok"]:
        remediations.append("Install uv: https://astral.sh/uv/install.sh (or `winget install astral-sh.uv` on Windows).")
    if not prereqs["node"]["ok"]:
        remediations.append("Install Node.js 18+ (required by the skills installer; use WSL 2 on Windows).")
    if not prereqs["agents_cli"]["ok"] or not skills["ok"]:
        remediations.append("Run `uvx google-agents-cli==1.18.0 setup` to install agents-cli and all 7 skills.")
    if not auth["ok"]:
        remediations.append("Run `gcloud auth application-default login` or set GOOGLE_API_KEY in `.env`.")

    ready = len(remediations) == 0
    return {
        "status": "READY" if ready else "INCOMPLETE",
        "prerequisites": prereqs,
        "skills": skills,
        "auth": auth,
        "remediations": remediations,
    }


def run_diagnostics() -> dict[str, Any]:
    """Inspect the current local machine against Lesson 2 setup requirements."""
    prereqs = {
        "python": {
            "ok": sys.version_info >= (3, 11),
            "path": sys.executable,
            "version": sys.version.split()[0],
        },
        "uv": _probe_version("uv", ["--version"]),
        "node": _probe_version("node", ["--version"], min_version=(18, 0, 0)),
        "agents_cli": _probe_version("agents-cli", ["--version"]),
    }
    skills = check_skills_dir(Path.home() / ".agents" / "skills")
    auth = check_auth(os.environ, default_adc_path())
    return evaluate_environment(prereqs, skills, auth)


if __name__ == "__main__":
    report = run_diagnostics()
    print(f"Status: {report['status']}")
    print("Prerequisites:", {k: v["ok"] for k, v in report["prerequisites"].items()})
    print("Skills present:", len(report["skills"]["present"]), "/", len(REQUIRED_SKILLS))
    print("Auth configured:", report["auth"]["ok"], f"({report['auth']['method']})")
    if report["remediations"]:
        print("Next actions:")
        for step in report["remediations"]:
            print(f"  - {step}")
