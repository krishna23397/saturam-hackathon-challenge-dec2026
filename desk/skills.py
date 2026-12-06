"""CH10: skills are folders. `skills/<name>/SKILL.md` (front matter: name, description) plus optional `scripts/`.

Only the one-line description sits in context; the body loads when the model asks (`load_skill`). Deleting the folder
removes the capability: nothing else names a skill. This replaces "one more paragraph in the system prompt" (CH09
Break-it: 6 -> 18 lines).
"""

import re
from pathlib import Path

NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


def _front_matter(text):
    match = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not match:
        return {}, text
    meta = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    return meta, match.group(2)


def discover(root="skills") -> dict:
    found = {}
    for path in sorted(Path(root).glob("*/SKILL.md")):
        meta, _ = _front_matter(path.read_text(encoding="utf-8"))
        name = meta.get("name") or path.parent.name
        if NAME.match(name) and meta.get("description"):
            found[name] = {"description": meta["description"][:200], "dir": path.parent,
                           "needs": [x.strip() for x in meta.get("needs", "").split(",") if x.strip()]}
    return found


def one_liners(root="skills") -> str:
    skills = discover(root)
    if not skills:
        return ""
    lines = [f"- {name}: {info['description']}" for name, info in skills.items()]
    return "Skills (call load_skill with the name to read one before using it):\n" + "\n".join(lines)


def load(root, name) -> dict:
    skills = discover(root)
    if name not in skills:
        raise ValueError(f"UNKNOWN_SKILL: '{name}' is not installed")
    _, body = _front_matter((skills[name]["dir"] / "SKILL.md").read_text(encoding="utf-8"))
    scripts = sorted(p.name for p in (skills[name]["dir"] / "scripts").glob("*.py"))
    return {"skill": name, "instructions": body.strip(), "scripts": scripts}


def script_path(root, name, script) -> Path:
    skills = discover(root)
    if name not in skills:
        raise ValueError(f"UNKNOWN_SKILL: '{name}' is not installed")
    path = skills[name]["dir"] / "scripts" / script
    if "/" in script or not path.is_file():
        raise ValueError(f"UNKNOWN_SCRIPT: '{script}' is not part of skill '{name}'")
    return path
