"""Check the guides: links, headings and pictures exist, every picture is used, every guide is listed. Needs only Python."""
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
FILES = [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]


def anchors(path):
    text = re.sub(r"```.*?```", "", path.read_text("utf-8"), flags=re.S)
    return {re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-") for h in re.findall(r"^#+ (.+)$", text, re.M)}


problems, linked = [], {}
for file in FILES:
    found = re.findall(r"\]\(([^)\s]+)\)|src=\"([^\"]+)\"", file.read_text("utf-8"))
    linked[file] = set()
    for target in (a or b for a, b in found):
        if re.match(r"[a-z]+:", target):
            continue
        name, _, heading = unquote(target).partition("#")
        path = (file.parent / name).resolve() if name else file
        linked[file].add(path)
        if not path.exists():
            problems.append(f"{file.relative_to(ROOT)}: {target} does not exist")
        elif heading and heading not in anchors(path):
            problems.append(f"{file.relative_to(ROOT)}: no heading for {target}")

everything = set().union(*linked.values())
problems += [f"{p.relative_to(ROOT)} is not used" for p in (ROOT / "docs/images").iterdir() if p not in everything]
index = ROOT / "docs/README.md"
problems += [f"{p.relative_to(ROOT)} is not listed in docs/README.md" for p in FILES
             if p.parent == index.parent and p != index and p not in linked[index]]
print("\n".join(problems) or f"{len(FILES)} guides checked, no problems")
sys.exit(bool(problems))
