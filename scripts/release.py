"""
Puts a release's number where it belongs, and prints its notes.

    python3 scripts/release.py 0.2.0

The number goes into the server and the iPhone app, and becomes the heading of
what's under "Not released yet" in CHANGELOG.md. GitHub runs this for each
release, in .github/workflows/release.yml. docs/development.md has the steps.
"""
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent
VERSION = r"\d+\.\d+\.\d+"
# What comes right before the number, and right after it
PLACES = {
    "backend/app/__init__.py": ('__version__ = "', '"'),
    "ios/Smidgen/Info.plist": ("<key>CFBundleShortVersionString</key>\n\t<string>", "</string>"),
}
NOT_YET = "## Not released yet\n"


def check(version: str) -> None:
    if not re.fullmatch(VERSION, version):
        sys.exit(f"{version} isn't a version. It should look like 0.2.0.")
    tags = subprocess.run(["git", "tag"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split()
    earlier = [tag[1:] for tag in tags if re.fullmatch("v" + VERSION, tag)]
    newest = max(earlier, key=in_order, default=None)
    if newest and in_order(version) <= in_order(newest):
        sys.exit(f"The newest release is {newest}, so this one needs a higher number.")
    if newest and subprocess.run(["git", "merge-base", "--is-ancestor", f"v{newest}", "HEAD"], cwd=ROOT).returncode:
        sys.exit(f"This doesn't have {newest} in it. Merge that first, with: git merge v{newest}")


def in_order(version: str) -> list[int]:
    return [int(part) for part in version.split(".")]


def set_number(version: str) -> None:
    for name, (before, after) in PLACES.items():
        path = ROOT / name
        text, found = re.subn(re.escape(before) + VERSION + re.escape(after), before + version + after, path.read_text())
        if found != 1:
            sys.exit(f"Couldn't find the version in {name}.")
        path.write_text(text)


def take_notes(version: str) -> str:
    path = ROOT / "CHANGELOG.md"
    earlier, heading, rest = path.read_text().partition(NOT_YET)
    notes = re.split(r"^## ", rest, maxsplit=1, flags=re.MULTILINE)[0].strip()
    if not heading or not notes:
        sys.exit('CHANGELOG.md has nothing under "Not released yet".')
    if not re.search(r"^\*\*iPhone app:\*\* ", notes, flags=re.MULTILINE):
        sys.exit('The notes have to say whether people need to install the iPhone app again, in a line that starts with "**iPhone app:** ".')
    path.write_text(f"{earlier}## {version} ({date.today()})\n{rest}")

    # The page of a release isn't next to the guides, so links to them have to be whole
    guides = f"https://github.com/adbsmith/smidgen/blob/v{version}/"
    notes += (
        "\n\nThe deployment guide explains how to [install](docs/deployment.md#install-with-docker) "
        "and [update](docs/deployment.md#update-the-app) Smidgen."
    )
    return re.sub(r"\]\((?!https?:|#)", f"]({guides}", notes)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    check(sys.argv[1])
    set_number(sys.argv[1])
    print(take_notes(sys.argv[1]))
