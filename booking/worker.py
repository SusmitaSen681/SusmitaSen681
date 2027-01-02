"""The worker. Empties the queue of booking requests, one batch at a time.

Queue    = open GitHub issues titled "book B5" or "cancel B5"
Database = booking/state.json on the main branch
Lock     = git push. It is refused if someone else pushed first.

The order matters: save first, reply second. If we crash in between, the
request is still open, so the next run finds it and sends the same answer.
"""
import json
import random
import subprocess
import time
from pathlib import Path

from rules import decide, new_state, parse

STATE = "booking/state.json"


class Conflict(Exception):
    """Another worker pushed before us."""


class Repo:
    def __init__(self, path, branch="main"):
        self.path, self.branch = Path(path), branch

    def git(self, *args):
        try:
            return subprocess.run(["git", *args], cwd=self.path, check=True, capture_output=True, text=True).stdout
        except subprocess.CalledProcessError as e:
            e.add_note(e.stderr)  # so the log says why, not only that it failed
            raise

    def refresh(self):
        self.git("fetch", "-q", "origin", self.branch)
        self.git("reset", "-q", "--hard", f"origin/{self.branch}")

    def load(self):
        file = self.path / STATE
        return json.loads(file.read_text()) if file.exists() else new_state()

    def save(self, state, message):
        (self.path / STATE).write_text(json.dumps(state, indent=1) + "\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        try:
            self.git("push", "-q", "origin", f"HEAD:{self.branch}")
        except subprocess.CalledProcessError as e:
            # Only a refused push means "someone was faster". A network or
            # permission error is a real failure and must not look like one.
            if any(w in e.stderr for w in ("rejected", "cannot lock ref", "failed to update ref")):
                raise Conflict from e
            raise


def run_batch(repo, queue, render=lambda repo, state: None, crash=lambda where: None):
    """Answer everything waiting in the queue. Returns how many were answered."""
    repo.refresh()
    state = repo.load()
    batch = [r for r in queue.waiting() if parse(r["title"])]
    if not batch:
        return 0

    before = len(state["done"])
    answers = [(r, decide(state, r)) for r in batch]
    if len(state["done"]) > before:  # skip the save if a crashed run already did it
        render(repo, state)
        crash("before save")
        repo.save(state, f"Booking: {len(batch)} request(s)")
    crash("after save")

    for request, answer in answers:
        queue.reply(request, answer, state)
    return len(batch)


def drain(repo, queue, render=lambda repo, state: None, crash=lambda where: None, tries=12):
    """Keep going until the queue is empty. On a conflict, wait a little and retry."""
    conflicts = 0
    while conflicts < tries:
        try:
            n = run_batch(repo, queue, render, crash)
        except Conflict:
            conflicts += 1
            time.sleep(random.uniform(0, min(2.0, 0.05 * 2 ** conflicts)))
            continue
        if not n:
            return
    raise RuntimeError("Too many conflicts. The requests are still open, so the next run will take them.")
