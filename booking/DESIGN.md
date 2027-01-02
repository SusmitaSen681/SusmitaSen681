# How the seat booking works

The seats on [my profile](https://github.com/SusmitaSen681) are a small but complete booking system. This page explains how it is built, what I decided against, and what I would change for a real cinema.

## What it must do

1. A seat is sold to one person only.
2. Nobody is told "booked" unless the seat is saved.
3. No request disappears, even if the program dies half way.
4. It costs nothing to run and needs no server.

Speed is not on the list. Waiting half a minute is fine here. Selling a seat twice is not. So when the two are in conflict, **correct wins over fast**.

## The parts

| In a normal system | Here |
|---|---|
| Queue | Open issues titled `book B5` |
| Worker | One GitHub Actions run |
| Database | [`state.json`](state.json) on the main branch |
| Lock | `git push`, which GitHub refuses if someone else pushed first |
| Web page | The README, redrawn after every booking |

```mermaid
sequenceDiagram
    participant V as Visitor
    participant Q as Issues (queue)
    participant W as Worker
    participant G as Git (database)
    V->>Q: book B5
    Q->>W: starts a run
    W->>G: read the latest state
    W->>Q: read all open requests
    W->>W: decide, oldest first
    W->>G: push the new state
    alt someone pushed first
        G-->>W: refused
        W->>G: read again and retry
    else accepted
        G-->>W: saved
        W->>V: "B5 is yours", close the issue
    end
```

## Five decisions

**1. `git push` is the lock.**
A push only works if nobody else has pushed since we last read. That is *compare and swap*: "save this, but only if nothing changed." I did not need a separate lock, and a lock can be left behind by a program that died.

**2. Save first, reply second.**
If the worker dies between the two steps, the seat is saved and the visitor has not heard yet. The issue is still open, so the next run replies. The other order is worse: a visitor could hear "booked" for a seat that was never saved.

**3. Answering twice is safe.**
Because of decision 2, a request can be handled more than once. So every answer is stored next to its issue number. If the same request comes again, it gets the same answer and nothing changes. This is called *idempotency*.

There is a trap here. Asha cancels B5, Ravi books it, and then Asha's cancel is handled a second time. Without the stored answer, Ravi would lose his seat. There is a [test](test_rules.py) for exactly this.

**4. A run empties the whole queue.**
Only one run works at a time. By default, GitHub keeps one more waiting and cancels the others. If each run handled only its own issue, a cancelled run would mean a lost booking. So every run handles *everything* that is open, and a cancelled run costs nothing.

**5. Every booking gets a new picture name.**
GitHub caches images. If B5 always used the same file, people would see the old seat for a while. A new name for each booking means the cache never has to be cleared.

## What can go wrong

| Problem | What happens |
|---|---|
| Two people want the same seat | The older issue wins. The other person gets a list of free seats. |
| Two workers run together | One push is refused. That worker reads again and decides again. |
| The worker dies before saving | Nothing changed. The next run starts over. |
| The worker dies after saving | The next run sends the missing reply. |
| A run never starts | A daily run picks up whatever is still open. |
| Someone wants all the seats | One seat per person. |
| Someone writes code in the title | Titles are matched against a strict pattern and never reach the shell. |
| A photo does not load | The seat shows the first letter of the name. |

[`stress.py`](stress.py) tests the first four on a real git repository, with workers that are killed at random. It also runs the same test with the lock removed, because a test that cannot fail proves nothing.

What it does not test: GitHub itself. The issue queue is replaced by a small stand-in.

## Where this design stops

- **One batch at a time.** A run needs several seconds to start and handles 25 requests per save. Good for a profile page, far too slow for a ticket sale.
- **The saved answers keep growing.** At about 20 bytes each, that only matters after a few lakh requests.
- **Issue numbers decide who was first.** If GitHub shows an older issue late, a newer one can win the seat. It is still sold only once.

## The same system for 1 lakh people

Say 1 lakh people want 500 seats and arrive in the first minute.

- **Bookings:** 1,00,000 in 60 seconds is about 1,700 per second. The first few seconds are much worse, so I would plan for about 10 times that.
- **Looking at the seat map:** if everyone refreshes every 5 seconds, that is 20,000 reads per second.
- **Seats that can really be sold:** 500. So more than 99% of the requests must fail, and they should fail quickly and cheaply.

| Now | Then | Why |
|---|---|---|
| Issues as the queue | A waiting room that lets in a few hundred people per second | The database never sees the full crowd |
| `state.json` | A SQL table with one row per seat | Two people who want different seats no longer wait for each other |
| `git push` as the lock | `UPDATE seats SET held_by = ? WHERE id = ? AND held_by IS NULL` | The same idea, for one seat instead of the whole hall |
| Booked at once | Hold the seat for a few minutes, then pay | People need time to pay, and unpaid seats must come back |
| Answer stored by issue number | Payment stored by a unique payment ID | Payment companies can send the same message twice |
| Page redrawn after every booking | Seat map from a cache that is a second or two old | An old map is fine, because the `UPDATE` makes the final decision |

I would split the data by show, because one booking never touches two shows. One very popular show is still a single hot spot. The waiting room is there for that.

What stays the same is decisions 1, 2 and 3. They matter at 40 seats, and they matter at 1 lakh people.

## Run it

```bash
git clone https://github.com/SusmitaSen681/SusmitaSen681.git
cd SusmitaSen681
python3 -m unittest discover booking   # the rules
python3 booking/stress.py              # tries to break it, takes a minute or two
```

You need Python 3 and git. There is nothing to install.

| File | Its job |
|---|---|
| [`rules.py`](rules.py) | Who gets the seat. No network and no git. **Start reading here.** |
| [`worker.py`](worker.py) | Read, decide, save, reply, retry |
| [`github_run.py`](github_run.py) | Talks to GitHub and draws the seats |
| [`stress.py`](stress.py) | Tries to break it |
