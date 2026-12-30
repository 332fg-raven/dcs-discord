"""Write the changes since the previous release, taken from the merged pull requests.

Needs GITHUB_REPOSITORY and GITHUB_TOKEN, and the whole Git history. Pull request text is written
by anyone, so it only ever goes into the file.
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import urllib.request

SKIP_LABEL = "skip-changelog"
# heading -> labels that put a pull request under it, the last one takes the rest
HEADINGS = (("Added", {"enhancement", "feature"}), ("Fixed", {"bug"}), ("Changed", set()))


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, encoding="utf-8", check=True).stdout.strip()


def previous_tag():
    """The last release before this commit, or None."""
    try:
        return git("describe", "--tags", "--abbrev=0", "--match", "v*", "HEAD")
    except subprocess.CalledProcessError:
        return None


def commits_since(tag):
    """(hash, subject) on the branch itself, oldest first."""
    log = git("log", "--first-parent", "--reverse", "--format=%H %s", f"{tag}..HEAD")
    return [tuple(line.split(" ", 1)) for line in log.splitlines()]


def pulls_of(commit):
    url = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/commits/{commit}/pulls"
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def summaries(pull):
    """The "Release note" section of the description, else the title. A list makes several entries."""
    body = re.sub(r"<!--.*?-->", "", (pull.get("body") or "").replace("\r\n", "\n"), flags=re.DOTALL)
    section = re.search(r"^##+[ \t]*Release notes?[ \t]*$(.*?)(?=^#|\Z)", body,
                        re.MULTILINE | re.DOTALL | re.IGNORECASE)
    lines = [line.strip() for line in section.group(1).splitlines()] if section else []
    entries = []
    new_entry = True
    for line in lines:
        item = re.match(r"[-*+][ \t]+(.*)", line)
        if not line:
            new_entry = True
        elif item or new_entry:
            entries.append(item.group(1) if item else line)
            new_entry = False
        else:  # a wrapped line
            entries[-1] += " " + line
    return entries or [pull["title"].strip()]


def notes(commits, pulls_of):
    """The sections of the release, as Markdown."""
    sections = {heading: [] for heading, _ in HEADINGS}
    others, seen = [], set()
    for commit, subject in commits:
        pulls = [pull for pull in pulls_of(commit) if pull.get("merged_at")]
        if not pulls:
            others.append(f"- {subject} ({commit[:7]})")
        for pull in pulls:
            labels = {label["name"].lower() for label in pull.get("labels") or []}
            if pull["number"] in seen or SKIP_LABEL in labels:
                continue
            seen.add(pull["number"])
            heading = next((name for name, wanted in HEADINGS if labels & wanted), HEADINGS[-1][0])
            author = (pull.get("user") or {}).get("login")
            credit = f"#{pull['number']}, @{author}" if author else f"#{pull['number']}"
            sections[heading] += [f"- {text} ({credit})" for text in summaries(pull)]
    if others:
        sections["Other commits"] = others
    return "\n\n".join(f"### {heading}\n\n" + "\n".join(lines)
                       for heading, lines in sections.items() if lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("output")
    args = parser.parse_args()

    tag = previous_tag()
    if tag:
        text = notes(commits_since(tag), pulls_of) or "No notable changes."
    else:  # there is nothing to compare with
        text = "First release."
    with open(args.output, "w", encoding="utf-8") as handle:
        handle.write(f"## {args.version} - {datetime.date.today()}\n\n{text}\n")


if __name__ == "__main__":
    main()
