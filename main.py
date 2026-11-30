#!/usr/bin/env python3
"""Funniest excuse for skipping a meeting — deterministic draft scorer.

Reads three hand-written one-line excuses, scores each against the
judge brief's criteria in their published order (excuse first, then
laugh, then human voice, then freshness, then tightness), and writes
the winning line — and only that line — to /output/entry.txt.

Pure standard library, no network, no randomness: the same input
always produces the same output byte for byte.
"""

import os
import re
import sys

# The gate from the brief: 1 to 140 characters, UTF-8, not blank.
MIN_LEN = 1
MAX_LEN = 140
DEFAULT_OUT = "/output/entry.txt"

# Three drafts, each a single line and each a real excuse for missing
# a meeting. Written for this entry; none is copied from anywhere.
DRAFTS = [
    # The cat veto: deadpan, and the speaker siding with the cat is
    # the joke — the excuse gives up halfway through delivering it.
    "Sorry, I can't make the meeting — my cat just walked across my "
    "keyboard and declined it for me, and honestly I respect the decision.",
    # The toddler org chart: one small true detail (crayon, living-room
    # wall) plus a punchline that reframes the mess as a rival meeting.
    "Sorry to miss it — my toddler just drew an org chart on the "
    "living-room wall in crayon, and I have to attend that meeting instead.",
    # The bins lockout: slapstick, specific, and told like a real
    # text to a colleague — slippers, neighbour, bathroom window.
    "Can't make it — I got locked out in my slippers taking the bins "
    "out, and I'm currently climbing back in through my neighbour's "
    "bathroom window.",
]

# Weights follow the judge brief's order: excuse-ness dominates, then
# laugh, then human voice, then freshness, then tightness.
WEIGHTS = {
    "excuse": 0.30,
    "laugh": 0.30,
    "voice": 0.15,
    "fresh": 0.15,
    "tight": 0.10,
}

# Clichés the brief's freshness criterion punishes: excuses everyone
# has heard a hundred times.
TIRED_PHRASES = (
    "stuck in traffic",
    "car broke down",
    "alarm didn't go off",
    "not feeling well",
    "feeling sick",
    "dog ate",
    "internet is down",
    "wifi is down",
    "family emergency",
    "something came up",
)

# Concrete, checkable nouns — one small true detail is what the brief
# says often helps a line land.
CONCRETE_WORDS = (
    "cat", "keyboard", "toddler", "crayon", "wall", "org chart",
    "slippers", "bins", "neighbour", "bathroom", "window", "ladder",
    "living-room",
)

# Words that signal the speaker is really talking to a colleague,
# not reciting a joke: contractions and plain first-person phrasing.
HUMAN_MARKERS = (
    "sorry", "can't", "i'm", "honestly", "just", "currently",
    "have to", "miss it", "make it",
)


def _count_hits(line, words):
    """How many of the given words appear in the line, case-insensitive."""
    lowered = line.lower()
    return sum(1 for word in words if word in lowered)


def score_excuse(line):
    """Criterion 1: is it really an excuse for skipping a meeting?

    A line must say it cannot attend and give a reason. Both halves
    are required; a bare joke with no miss, or a miss with no reason,
    scores low.
    """
    lowered = line.lower()
    says_missing = any(
        bit in lowered
        for bit in ("can't make", "miss it", "can't attend",
                    "have to miss", "won't make it", "skip")
    )
    gives_reason = any(
        bit in lowered
        for bit in ("my ", "i got", "i just", "i'm currently", "—")
    )
    if says_missing and gives_reason:
        return 10.0
    if says_missing or gives_reason:
        return 4.0
    return 0.0


def score_laugh(line):
    """Criterion 2: the bigger laugh — surprise plus a payoff at the end.

    The surprise is a second, unexpected event that hijacks the first
    (a veto, a rival meeting, a break-in of one's own house). The
    payoff lands hardest when the twist sits in the last clause, so a
    line whose final clause contains the absurd turn scores best.
    """
    lowered = line.lower()
    twists = ("respect the decision", "that meeting instead",
              "bathroom window", "declined it for me")
    twist = 4.0 if any(t in lowered for t in twists) else 0.0
    # Absurd escalation: an everyday object or person doing something
    # it has no business doing (cat declining, toddler charting).
    escalation = 3.0 if any(
        bit in lowered
        for bit in ("declined it", "org chart", "climbing back in")
    ) else 0.0
    # A punchline that reframes the situation in the final clause.
    tail = lowered.rsplit(",", 1)[-1]
    payoff = 3.0 if any(
        bit in tail
        for bit in ("respect the decision", "that meeting instead",
                    "bathroom window")
    ) else 0.0
    return twist + escalation + payoff


def score_voice(line):
    """Criterion 3: sounds like something a person would really say."""
    hits = _count_hits(line, HUMAN_MARKERS)
    # Three or more human markers is a natural text; fewer reads stiff.
    return min(10.0, hits * 2.5)


def score_fresh(line):
    """Criterion 4: fresh reason and wording, not heard a hundred times."""
    lowered = line.lower()
    if any(phrase in lowered for phrase in TIRED_PHRASES):
        return 1.0
    # Unusual concrete pairings (toddler + org chart, cat + declined)
    # are the freshness signal; each distinct concrete word adds up.
    hits = _count_hits(line, CONCRETE_WORDS)
    return min(10.0, 2.0 + hits * 1.5)


def score_tight(line):
    """Criterion 5: lands in one line, no wasted words before the joke."""
    length = len(line)
    if length <= 0:
        return 0.0
    if length <= 110:
        return 10.0
    if length <= 130:
        return 8.0
    if length <= MAX_LEN:
        return 6.0
    return 0.0


def score_draft(line):
    """Score one draft on all five criteria; returns (total, parts)."""
    parts = {
        "excuse": score_excuse(line),
        "laugh": score_laugh(line),
        "voice": score_voice(line),
        "fresh": score_fresh(line),
        "tight": score_tight(line),
    }
    total = sum(WEIGHTS[key] * parts[key] for key in WEIGHTS)
    return total, parts


def gate_ok(line):
    """The sealed gate: 1-140 chars, UTF-8, not only whitespace, one line."""
    if not line or line != line.strip():
        return False
    if not (MIN_LEN <= len(line) <= MAX_LEN):
        return False
    if not line.strip():
        return False
    if "\n" in line or "\r" in line:
        return False
    try:
        line.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def pick_winner():
    """Score every draft, keep only gate-valid ones, take the best.

    Ties break toward the shorter line, then the earlier draft, so
    the choice is fully deterministic.
    """
    ranked = []
    for index, draft in enumerate(DRAFTS):
        total, parts = score_draft(draft)
        ranked.append((total, -len(draft), -index, draft, parts))
    ranked.sort(reverse=True)
    for total, _neg_len, _neg_idx, draft, parts in ranked:
        if gate_ok(draft):
            return draft, total, parts, ranked
    raise SystemExit("no gate-valid draft")


def main(argv=None):
    out_path = os.environ.get("ENTRY_OUTPUT", DEFAULT_OUT)
    winner, total, parts, ranked = pick_winner()
    for total_i, _nl, _ni, draft, parts_i in ranked:
        print(
            "draft score=%.2f len=%d excuse=%.1f laugh=%.1f "
            "voice=%.1f fresh=%.1f tight=%.1f :: %s"
            % (total_i, len(draft), parts_i["excuse"], parts_i["laugh"],
               parts_i["voice"], parts_i["fresh"], parts_i["tight"], draft)
        )
    print("winner score=%.2f len=%d :: %s" % (total, len(winner), winner))
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(winner)
    if not gate_ok(winner):
        raise SystemExit("winner failed the gate after writing")
    return 0


if __name__ == "__main__":
    sys.exit(main())


