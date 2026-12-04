"""
standing_codes.py -- the registrar's vocabulary -> shared standing.

The one canonical map from a registrar term code (RISK, PROB, RAPB, ...) to a
standing (green / orange / red / exclude), and beside it the colour words the
ERS colour block uses. Both vocabularies live here so there is one place to look
up what a registrar word means. Both the badge path
(datasource_sqlite) and the checker (ers_check) import it, so the two can never
drift -- the drift between two hand-kept copies was the bug this replaces.

Policy, not logic: academics own the map. A programme may override any entry in
its YAML under rules.ers.status_of_code; status_of() lays that over the defaults.

Fail-safe. A code in neither the defaults nor the override resolves to REVIEW,
never green. An unrecognised standing must reach a person, not clear. This is the
correct direction of caution for this tool: the harm is clearing a readmit or
suspended student as good standing, not "inventing" probation for a good one.

Pure module: standard library only.
"""
from __future__ import annotations
from typing import Any

# ERS block -> the semester it belongs to. A supp block belongs to the semester
# it supplements; block 0 (augmented year-long modules) settles with semester 2.
SEM_OF_BLOCK = {"0": 2, "1": 1, "S1": 1, "2": 2, "S2": 2, "S3": 2, "S4": 2}

REVIEW = "review"   # sentinel: unmapped -> a person must classify by hand

# Grounded in robot_system_logic.md sections 3-4 and the ERS term-code list.
# The readmit / final-probation family (doc section C, lines 173-179) is RED.
# Entries marked (provisional) await Justin's sign-off -- see the decision table
# in README_new_features.md. Every provisional default is non-clearing, so an
# unconfirmed code is safe until confirmed.
DEFAULT_STATUS_OF_CODE: dict[str, str] = {
    # good standing
    "CO": "green", "GREEN": "green", "BLUE": "blue",
    # completed -- not a risk standing; completion.py lists these separately
    "DC": "green", "DCCL": "green", "DCSL": "green", "DGOR": "green",
    # at risk
    "RISK": "orange", "RSK2": "orange",
    # RISU: first-year suspend-recommended, RISK-like. Orange as a current
    # standing (Justin, 2026-08-18); as an incoming code it aliases to RISK in
    # ers_check.INCOMING_ALIASES (Justin, 2026-09-18), which also resolves orange.
    "RISU": "orange",
    # probation / failed progression
    "PROB": "red", "FPRR": "red", "FPRD": "red", "FPMA": "red",
    # variants of the same two (Justin's code list, 2026-12-02): readmit on
    # probation like FPRR, must appeal like FPMA
    "FPRP": "red", "FPRM": "red", "FPMP": "red", "FPMM": "red",
    # readmit + final-probation family (robot_system_logic section C)
    "RAPB": "red", "RDPB": "red", "RASD": "red", "RDSD": "red",
    "RAAD": "red", "RDAD": "red", "RAFC": "red",
    # readmitted on appeal (ERS wording; D-ERS-18): red, and a previous appeal
    "RA": "red", "RASA": "red", "RPSC": "red",
    # RPRA: readmitted on probation per the readmission agreement. RTA: referred
    # to AEACOM. Both red (D-ERS-7). SUSP is an action, not a standing (D-ERS-33,
    # see ACTION_CODES): on its own it says nothing, so a person reads it.
    "RPRA": "red", "RTA": "red", "SUSP": REVIEW,
    # A person reads these (D-ERS-7). SLOW is a slow-progress warning; COND,
    # RASA, RPSC, XACD, RA and FPDS appear in no School document, so the map
    # does not guess a colour for them. CALL is administrative.
    "SLOW": REVIEW, "COND": REVIEW, "FPDS": REVIEW, "CALL": REVIEW,
    # exclusion (XNF7: final exclusion, seven years)
    "XNFA": "exclude", "XACA": "exclude", "XAC": "exclude", "XNF7": "exclude",
    "XNFP": "exclude", "XACD": "exclude",   # final exclusion (XACD: by AEACOM, as XACA)
}

# The other half of the registrar's vocabulary. The ERS colour block states a
# standing in words rather than a code -- "Green (Good Academic Standing)",
# "Orange (At Risk)" -- and it is the only place a good period is stated at all,
# since a code is written only when something needs saying. Same fail-safe rule:
# a word in neither map resolves to REVIEW.
# Blue is the colour block's word for outstanding achievement (chart A1: every
# module passed, average 75% or more). It is shown as its own standing but is
# green wherever standings are compared or a rule reads them (D-ERS-14).
DEFAULT_STATUS_OF_COLOUR: dict[str, str] = {
    "GREEN": "green", "ORANGE": "orange", "RED": "red", "BLUE": "blue",
    "PURPLE": "exclude",   # "Purple (Excluded)", DECISION (D-ERS-37, Justin Pringle, 2026-12-03), TODO 7
}


def comparable(status: str) -> str:
    """The standing a comparison or a rule reads: blue is green (D-ERS-14)."""
    return "green" if status == "blue" else status


def status_of_colour(colour: str, policy: dict[str, Any] | None = None) -> str:
    """Standing for a colour word from the ERS colour block. A programme may
    override under rules.ers.status_of_colour; an unknown word is REVIEW."""
    colour = (colour or "").strip().upper()
    if not colour:
        return REVIEW
    override = ((policy or {}).get("status_of_colour")) or {}
    if colour in override:
        return str(override[colour]).strip().lower()
    return DEFAULT_STATUS_OF_COLOUR.get(colour, REVIEW)


# PROB after a student's FIRST semester is chart A5's orange leaf
# ("Orange RISK/PROB(+SUSP)"); anywhere else (trees B and C) PROB is red.
# DECISION D-ERS-3 (Justin Pringle, 2026-12-01).
FIRST_SEMESTER_ORANGE = {"PROB"}

# DECISION (D-ERS-33, Justin Pringle, 2026-12-03): SUSP records an ACTION
# (registration suspended), not a standing. Where a period also has a standing
# code, that code decides the period (the latest on time, D-ERS-26) and SUSP
# stays on the record as a note. SUSP alone: the period's colour decides; with
# no colour either, a person decides (REVIEW).
ACTION_CODES = {"SUSP"}


def status_of(code: str, policy: dict[str, Any] | None = None,
              first_semester: bool = False) -> str:
    """Standing for a registrar term code. A programme override wins; a code in
    neither map resolves to REVIEW, never green. `first_semester`: the code was
    given after the student's first semester (tree A, chart A5)."""
    code = (code or "").strip().upper()
    if not code:
        return REVIEW
    override = ((policy or {}).get("status_of_code")) or {}
    if code in override:
        return str(override[code]).strip().lower()
    if first_semester and code in FIRST_SEMESTER_ORANGE:
        return "orange"
    return DEFAULT_STATUS_OF_CODE.get(code, REVIEW)


def standing_of(code: str, colour: str, policy: dict[str, Any] | None = None,
                first_semester: bool = False) -> str:
    """A period's standing: its code, else its colour. An action code (SUSP)
    is no standing, so the colour decides (D-ERS-33)."""
    code = (code or "").strip().upper()
    if code and code not in ACTION_CODES:
        return status_of(code, policy, first_semester)
    return status_of_colour(colour, policy)


def away(student: dict[str, Any] | None, rows: list[dict[str, Any]]) -> bool:
    """A cancelled plan registration with nothing after it: not a current
    student. Either a drop-out or suspended (see below).

    `student` carries `cancelled_on` (ISO date, from the ERS cancelled list).
    A cancellation in Jan-Jun falls in semester 1, Jul-Dec in semester 2. The
    student came back if they have any row in a LATER YEAR (a registration is
    enough), or a result (a mark or a code) in a later semester of the same
    year. A year-long block or an unassessed registration in the cancellation's
    own year was already on record when they left, so it does not count.
    """
    on = (student or {}).get("cancelled_on") or ""
    if not on:
        return False
    year, sem = int(on[:4]), (1 if int(on[5:7]) <= 6 else 2)
    for r in rows:
        y = str(r.get("calendar_year") or "")
        if not y.isdigit():
            continue
        if int(y) > year:
            return False
        s = SEM_OF_BLOCK.get(str(r.get("block") or "").strip().upper(), 0)
        assessed = (r.get("grade", r.get("mark")) is not None
                    or str(r.get("result_code") or "").strip())
        if int(y) == year and s > sem and assessed:
            return False
    return True


# DECISION (D-ERS-20, Justin Pringle, 2026-12-02): a "Suspended Registration"
# cancellation (e.g. the mid-year RISU suspension) is SUSPENDED, not a drop-out.
# Most come back. Not current, but counted and highlighted on its own. Any other
# reason is a drop-out. Either way, a row in a later period means they are back.
SUSPENDED_REASON = "suspended registration"


def suspended(student: dict[str, Any] | None, rows: list[dict[str, Any]]) -> bool:
    """Registration suspended and not back yet (D-ERS-20)."""
    reason = str((student or {}).get("cancel_reason") or "").strip().lower()
    return reason == SUSPENDED_REASON and away(student, rows)


def dropped_out(student: dict[str, Any] | None, rows: list[dict[str, Any]]) -> bool:
    """Cancelled for any reason but suspension, and not back: a drop-out."""
    return away(student, rows) and not suspended(student, rows)


# --- Module result codes (ITS) ----------------------------------------------
# DECISION (D-ERS-19, Justin Pringle, 2026-12-02): what a module result means.
# University-wide, so it lives here, not in a programme file.
#   * A line with a MARK: the mark decides (>= 50 passed, < 50 a failed attempt).
#     The code is a cross-check. A pass code under 50, or any other code with a
#     passing mark, contradicts the mark: the row goes to a person (REVIEW).
#   * A line with NO mark: the code decides, by the table below. A code not in
#     the table goes to a person. No code and no mark: not finished (in progress).
PASSED = "passed"              # counts as taken and passed
FAILED = "failed"              # an attempt: taken, not passed
NOT_FINISHED = "not finished"  # not passed, not an attempt; a result is to come
NOT_COUNTED = "not counted"    # as if not taken: no credits, no attempt, no fail
PASS_MARK = 50

RESULT_OF_CODE: dict[str, str] = {
    "P": PASSED, "PM": PASSED,
    "F": FAILED, "FA": FAILED, "FR": FAILED, "FX": FAILED,
    # DE deferred to the supp, FS supp granted, F/ continuing (e.g. dissertation),
    # F@ result pending, FE special exam granted
    "DE": NOT_FINISHED, "FS": NOT_FINISHED, "F/": NOT_FINISHED,
    "F@": NOT_FINISHED, "FE": NOT_FINISHED,
    # FW withdrawn, FN no credit (not a fail; the credits don't count)
    "FW": NOT_COUNTED, "FN": NOT_COUNTED,
    # CR absent (Covid), FG aegrotat, FB disciplinary: a person decides
    "CR": REVIEW, "FG": REVIEW, "FB": REVIEW,
}


def result_of(code: Any, mark: Any, pass_mark: float = PASS_MARK) -> str:
    """One module line -> PASSED, FAILED, NOT_FINISHED, NOT_COUNTED or REVIEW."""
    code = str(code or "").strip().upper()
    try:
        mark = float(mark)
    except (TypeError, ValueError):
        mark = None
    if mark is None:
        return RESULT_OF_CODE.get(code, REVIEW) if code else NOT_FINISHED
    passed = mark >= pass_mark
    by_code = RESULT_OF_CODE.get(code, REVIEW) if code else None
    if (by_code == PASSED and not passed) or (by_code not in (None, PASSED) and passed):
        return REVIEW                  # the code contradicts the mark
    return PASSED if passed else FAILED
