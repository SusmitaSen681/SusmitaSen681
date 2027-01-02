"""Connects the worker to GitHub. This is what the workflow runs."""
import base64
import html
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from rules import COLS, ROWS, SEATS, parse
from worker import Repo, drain

API = "https://api.github.com"
BATCH = 25


def call(method, path, body=None):
    request = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=20) as r:
        return json.load(r)


class Issues:
    """Open issues are the queue. Oldest first."""

    def __init__(self, name):
        self.name, self.owner, self.batch, self.answered = name, name.split("/")[0], [], set()

    def waiting(self):
        found = {i["number"]: i for i in call("GET", f"/repos/{self.name}/issues?state=open&sort=created&direction=asc&per_page=100")}
        # A new issue can take a moment to show up in the list, so ask for ours by number too.
        mine = os.environ.get("ISSUE")
        if mine and int(mine) not in found:
            issue = call("GET", f"/repos/{self.name}/issues/{int(mine)}")
            if issue["state"] == "open":
                found[issue["number"]] = issue
        self.batch = [{"issue": n, "title": i["title"], "user": i["user"]["login"], "owner": i["user"]["login"] == self.owner,
                       "created": i["created_at"]}
                      for n, i in sorted(found.items())
                      if "pull_request" not in i and parse(i["title"]) and n not in self.answered][:BATCH]
        return self.batch

    def reply(self, request, answer, state):
        path, seat = f"/repos/{self.name}/issues/{request['issue']}", parse(request["title"])[1]
        if call("GET", path)["state"] == "open":
            call("POST", path + "/comments", {"body": message(answer, seat, state, self.owner)})
            call("PATCH", path, {"state": "closed", "state_reason": "completed" if answer[:6] in ("booked", "cancel") else "not_planned"})
        self.answered.add(request["issue"])


def message(answer, seat, state, owner):
    page = f"https://github.com/{owner}"
    free = [s for s in SEATS if s not in state["seats"]][:5]
    return {
        "booked": f"Seat **{seat}** is yours. [See yourself in the hall]({page}#book-a-seat).\n\nTo give it back, open an issue titled `cancel {seat}`.",
        "booked_last": f"Seat **{seat}** is yours, and it was the last one. The house is full, so the next show is open now. [Back to the hall]({page}#book-a-seat).",
        "taken": f"Someone got **{seat}** before you. These are still free: {', '.join(free)}. [Pick another seat]({page}#book-a-seat).",
        "one_each": "You already have a seat in this show, and it is one per person.",
        "cancelled": f"Done. Seat **{seat}** is free again.",
        "not_yours": f"You are not sitting in **{seat}**, so there is nothing to cancel.",
    }[answer]


# ---------- Drawing ----------

def picture(user):
    """The visitor's photo as a data URI, or None if it cannot be loaded."""
    try:
        with urllib.request.urlopen(f"https://github.com/{user}.png?size=96", timeout=10) as r:
            kind, data = r.headers.get_content_type(), r.read(200_000)
        return f"data:{kind};base64,{base64.b64encode(data).decode()}" if kind in ("image/png", "image/jpeg") else None
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def chair(back, base, inside):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 62" width="64" height="62">'
            f'<rect x="9" y="3" width="46" height="42" rx="11" fill="{back}"/>{inside}'
            '<rect x="2" y="26" width="11" height="31" rx="5.5" fill="#64142a"/><rect x="51" y="26" width="11" height="31" rx="5.5" fill="#64142a"/>'
            f'<rect x="10" y="42" width="44" height="17" rx="7" fill="{base}"/></svg>')


def taken_chair(user):
    photo = picture(user)
    face = (f'<clipPath id="c"><circle cx="32" cy="24" r="17"/></clipPath><image href="{photo}" x="15" y="7" width="34" height="34" clip-path="url(#c)"/>' if photo else
            f'<circle cx="32" cy="24" r="17" fill="#3a2a00"/><text x="32" y="31" text-anchor="middle" font-family="sans-serif" font-size="20" font-weight="700" fill="#ffc21a">{html.escape(user[0].upper())}</text>')
    return chair("#ffc21a", "#e0a200", face)


def draw(repo, state, waits):
    """Writes the seat pictures and the hall part of the README."""
    folder = repo.path / "art/seats"
    wanted = {seat: f"{state['show']}-{seat}-{s['issue']}.svg" for seat, s in state["seats"].items()}
    for old in folder.glob("[0-9]*.svg"):
        if old.name not in wanted.values():
            old.unlink()
    for seat, name in wanted.items():  # a new name for every booking, so no old picture stays in a cache
        if not (folder / name).exists():
            (folder / name).write_text(taken_chair(state["seats"][seat]["user"]))

    name = os.environ["GITHUB_REPOSITORY"]
    rows = []
    for r in ROWS:
        cells = []
        for c in range(1, COLS + 1):
            seat = f"{r}{c}"
            if seat in wanted:
                user = html.escape(state["seats"][seat]["user"], quote=True)
                cells.append(f'<a href="https://github.com/{user}"><img src="art/seats/{wanted[seat]}" width="9.4%" alt="{seat}, taken by {user}" title="{seat}: {user}"></a>')
            else:
                link = f"https://github.com/{name}/issues/new?title=book+{seat}&body=Press+Create+to+book+seat+{seat}."
                cells.append(f'<a href="{link}"><img src="art/seats/free-{seat}.svg" width="9.4%" alt="{seat}, free" title="Book {seat}"></a>')
        rows.append("".join(cells))
    line = f"Show {state['show']}. **{len(wanted)} of {len(SEATS)} seats taken.**"
    if waits:
        line += f" A booking usually takes about {round(median(waits))} seconds."
    hall = '<p align="center">\n' + "<br>\n".join(rows) + f"\n</p>\n\n{line}"
    readme = repo.path / "README.md"
    text, n = re.subn(r"<!-- hall -->.*?<!-- /hall -->", lambda m: f"<!-- hall -->\n{hall}\n<!-- /hall -->", readme.read_text(), flags=re.S)
    if n != 1:
        raise RuntimeError("README.md needs exactly one <!-- hall --> ... <!-- /hall --> block")
    readme.write_text(text)


def main():
    queue = Issues(os.environ["GITHUB_REPOSITORY"])

    def render(repo, state):
        now = datetime.now(timezone.utc)
        new = [(now - datetime.fromisoformat(r["created"].replace("Z", "+00:00"))).total_seconds() for r in queue.batch]
        state["waits"] = (state.get("waits", []) + [round(s) for s in new if s < 600])[-50:]
        draw(repo, state, state["waits"])

    drain(Repo("."), queue, render)


if __name__ == "__main__":
    main()
