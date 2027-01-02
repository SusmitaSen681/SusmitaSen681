"""Tries hard to break the booking system. Run: python3 booking/stress.py

Many workers run at the same time on a real git repository. Some of them are
killed half way through. At the end we check that
  1. no seat was sold twice,
  2. no request was lost,
  3. nobody was told "booked" without getting the seat.

Then the same test runs with the safety switched off, to show that it matters.
"""
import argparse
import json
import random
import shutil
import subprocess
import tempfile
import threading
import time
from collections import defaultdict
from pathlib import Path

import rules
from worker import STATE, Conflict, Repo, drain


class Crash(Exception):
    pass


class FakeQueue:
    """Stands in for GitHub issues. Safe to use from many threads."""

    def __init__(self, requests):
        self.lock, self.open, self.replies = threading.Lock(), {}, defaultdict(list)
        self.todo = requests

    def arrive(self, request):
        with self.lock:
            self.open[request["issue"]] = request

    def waiting(self):
        with self.lock:
            return [self.open[i] for i in sorted(self.open)][:5]  # small batches, more collisions

    def reply(self, request, answer, state):
        with self.lock:
            self.replies[request["issue"]].append(answer)
            self.open.pop(request["issue"], None)


class UnsafeRepo(Repo):
    """The broken version: overwrites whatever is there, like 'check, then book'."""

    def save(self, state, message):
        (self.path / STATE).write_text(json.dumps(state, indent=1) + "\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        for _ in range(50):
            try:
                return self.git("push", "-q", "--force", "origin", f"HEAD:{self.branch}")
            except subprocess.CalledProcessError:
                time.sleep(0.01)


def make_requests(n, seed):
    rnd, out, popular = random.Random(seed), [], rules.SEATS[:12]
    for i in range(1, n + 1):
        seat = rnd.choice(popular if rnd.random() < 0.6 else rules.SEATS)  # everyone wants the front
        word = "cancel" if rnd.random() < 0.08 else "book"
        out.append({"issue": i, "title": f"{word} {seat}", "user": f"user{rnd.randint(1, n // 2)}"})
    return out


def check(requests, queue):
    """Replay every answer that users saw, in order, and count the broken promises."""
    lost = sum(1 for r in requests if not queue.replies[r["issue"]])
    changed = sum(1 for a in queue.replies.values() if len(set(a)) > 1)
    return lost, changed


def sold_twice(history):
    """Count seats promised to a second person while the first still had them."""
    holder, twice, show = {}, 0, 1
    for show, request, answer in history:
        _, seat = rules.parse(request["title"])
        if answer.startswith("booked"):
            twice += (show, seat) in holder
            holder[(show, seat)] = request["user"]
        elif answer == "cancelled":
            holder.pop((show, seat), None)
    return twice


def run(requests, workers, crash_rate, repo_class, seed):
    root = Path(tempfile.mkdtemp())
    rnd, count, guard = random.Random(seed), defaultdict(int), threading.Lock()
    queue, arrived, errors = FakeQueue(requests), threading.Event(), []

    def sh(*a, cwd=root):
        Repo(cwd).git(*a[1:])

    def clone(name):
        sh("git", "clone", "-q", "hub.git", name)
        for k, v in (("user.name", "worker"), ("user.email", "worker@example.com"), ("gc.auto", "0")):
            sh("git", "config", k, v, cwd=root / name)
        return root / name

    sh("git", "init", "-q", "--bare", "-b", "main", "hub.git")
    first = clone("seed")
    (first / "booking").mkdir()
    (first / STATE).write_text(json.dumps(rules.new_state()))
    sh("git", "add", "-A", cwd=first), sh("git", "commit", "-qm", "start", cwd=first), sh("git", "push", "-q", "origin", "HEAD:main", cwd=first)

    def crash(where):
        with guard:
            if rnd.random() < crash_rate:
                count["crashes"] += 1
                raise Crash(where)

    def slow_network(repo, state):
        time.sleep(random.uniform(0, 0.04))  # time for someone else to get in between

    class Counted(repo_class):
        def save(self, state, message):
            try:
                super().save(state, message)
            except Conflict:
                with guard:
                    count["conflicts"] += 1
                raise

    def worker(n):
        repo = Counted(clone(f"w{n}"))
        while True:
            finished = arrived.is_set()
            try:
                drain(repo, queue, render=slow_network, crash=crash, tries=1000)
            except Crash:
                continue  # a new run starts, as it would on GitHub
            except subprocess.CalledProcessError as e:
                with guard:  # a real git error, not one of our planned crashes
                    errors.append(f"{' '.join(e.cmd)}: {(e.stderr or '').strip()}")
                return
            if finished and not queue.waiting():
                return
            time.sleep(0.01)

    started = time.time()
    threads = [threading.Thread(target=worker, args=(n,)) for n in range(workers)]
    for t in threads:
        t.start()
    for r in requests:
        queue.arrive(r)
        time.sleep(0.002)
    arrived.set()
    for t in threads:
        t.join()
    seconds = time.time() - started
    if errors:
        shutil.rmtree(root, ignore_errors=True)
        raise RuntimeError("git failed: " + " | ".join(sorted(set(errors))))

    final = Repo(clone("end")).load()
    shutil.rmtree(root, ignore_errors=True)
    lost, changed = check(requests, queue)
    # What users were told, compared with what is really saved.
    told = {i: a[0] for i, a in queue.replies.items() if a}
    broken = sum(1 for i, a in told.items() if final["done"].get(str(i)) != a)
    return {"seconds": seconds, "conflicts": count["conflicts"], "crashes": count["crashes"],
            "lost": lost, "changed": changed, "broken": broken, "twice": double_sales(requests, final, told)}


def double_sales(requests, final, told):
    """Seats where two people were both told "booked" with no cancel or new show in between.

    The saved order is the order of final["done"]. Replies that never reached the
    saved state are added at the end, because their owners still believe them.
    """
    by_id = {r["issue"]: r for r in requests}
    order = [int(i) for i in final["done"]] + [i for i in sorted(told) if str(i) not in final["done"]]
    history, show = [], 1
    for i in order:
        answer = told.get(i)
        if not answer:
            continue
        history.append((show, by_id[i], answer))
        show += answer == "booked_last"
    return sold_twice(history)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--requests", type=int, default=1000)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--crash", type=float, default=0.15)
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args()
    requests = make_requests(a.requests, a.seed)
    print(f"{a.requests} requests, {a.workers} workers at once, {a.crash:.0%} chance of a crash at each step\n")
    labels = [("twice", "Seats sold twice"), ("broken", "Replies that do not match what was saved"), ("lost", "Requests lost"),
              ("crashes", "Workers killed"), ("conflicts", "Pushes refused and retried"), ("seconds", "Seconds")]

    def show(title, result):
        print(title)
        for key, label in labels:
            print(f"  {label:42}{round(result[key]):>6}")
        print(flush=True)

    safe = run(requests, a.workers, a.crash, Repo, a.seed)
    show("With the lock", safe)
    ok = not (safe["twice"] or safe["broken"] or safe["lost"] or safe["changed"])

    # Only here to show what the lock protects us from. It does not decide pass or fail.
    try:
        show("Without the lock", run(requests, a.workers, a.crash, UnsafeRepo, a.seed))
    except RuntimeError as e:
        print(f"Without the lock\n  This run could not finish. {e}\n")

    print("PASS" if ok else "FAIL")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
