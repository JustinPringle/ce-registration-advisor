"""
completion.py -- who has finished, and who is one step short.

Two lists the coordinator hands to an administrator to capture:

  DG    Degree complete. Every prescribed module in the programme is passed
        (a pass code, or a mark >= 50). The student has met the curriculum.

  DGOR  Degree, only a practical requirement outstanding. Everything else is
        passed; what remains is a zero-credit practical -- vacation work, or a
        workshop/practice course -- captured outside the exam record. These
        students graduate the moment that pass lands, so admin watches them.

Both are pure read-outs of the transcript against the programme's own module
list -- no new thresholds, no judgement. A near-miss on any academic module
keeps a student off both lists.

Practical requirements are identified from the programme file by
`regadvisor_engine.is_practical_requirement` -- the one definition, shared with
the finalist plan.
"""
from __future__ import annotations
from typing import Any
import csv
from pathlib import Path

import regadvisor_engine as R
from standing_codes import result_of, PASSED

_ELECTIVE_TYPES = {"elective", "free_elective", "core_elective"}

# Block -> a within-year order, so the completing semester can be read off the
# latest passing period. Main semesters are 1 and 2; a supplementary sitting
# (S1/S2) is ordered just after its main semester but attributed to it. Block
# "0" (year/annual modules) sorts first.
_BLOCK_ORDER = {"0": 0.0, "1": 1.0, "S1": 1.5, "2": 2.0, "S2": 2.5}


def exempt_passes(exemptions: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """An exemption WITH credit, as a passed row with its credits and no mark
    (D-HB-2). For the degree check and prerequisites only; the ERS standing
    engine is never handed these. No mark, so the average mark is untouched;
    no block, so it adds no semester of registration."""
    return [{"course_code": e["module_code"], "module_code": e["module_code"],
             "module_name": e.get("module_name"), "credits": e.get("credits"),
             "result_code": "P", "mark": None, "calendar_year": e.get("calendar_year"),
             "block": ""}
            for e in exemptions or [] if e.get("result_text") == "Exemption with credit"]


def _passed_row(r: dict[str, Any]) -> bool:
    """A single result row counts as a pass (D-ERS-19, as the transcript index)."""
    return result_of(r.get("result_code"), r.get("grade", r.get("mark"))) == PASSED


def _period_key(year: Any, block: Any) -> tuple[int, float]:
    try:
        y = int(str(year).strip())
    except (TypeError, ValueError):
        y = 0
    return (y, _BLOCK_ORDER.get(str(block or "").strip(), 3.0))


def completion_period(rows: list[dict[str, Any]], prescribed_core: set[str],
                      exclude_core: set[str], rule: dict[str, Any],
                      core_len: int | None) -> tuple[int, int, bool] | None:
    """When the degree was completed: (year, semester, via_supplementary).

    A student is complete once every prescribed module is passed AND the
    elective rule is satisfied. Each requirement is dated by the FIRST period it
    was met; completion is the LATEST of those -- so a student whose last act was
    an elective (topping up in a later year) is dated by that elective, not by
    their last prescribed pass. The elective side accrues passes in period order
    and stops at the first period the whole rule holds. Vac-work (or any excluded
    code) is left out, so a DGOR student's academic completion period reports.
    """
    presc_first: dict[str, tuple[int, float]] = {}
    elec_first: dict[str, tuple[tuple[int, float], dict[str, Any]]] = {}
    for r in rows:
        if not _passed_row(r):
            continue
        code = R.core_code(r.get("module_code") or r.get("course_code") or "", core_len)
        if not code:
            continue
        k = _period_key(r.get("calendar_year"), r.get("block"))
        if code in prescribed_core:
            if code in exclude_core:
                continue
            if code not in presc_first or k < presc_first[code]:
                presc_first[code] = k
        elif not rule.get("options") or code in rule["options"]:
            # a non-prescribed pass is an elective; only the approved list
            # dates a DC student (D-HB-6)
            info = _elective_info(code, r.get("credits"))
            if code not in elec_first or k < elec_first[code][0]:
                elec_first[code] = (k, info)

    keys: list[tuple[int, float]] = list(presc_first.values())
    accum: list[dict[str, Any]] = []
    for k, info in sorted(elec_first.values(), key=lambda x: x[0]):
        accum.append(info)
        if electives_status(accum, rule)[0]:
            keys.append(k)
            break
    if not keys:
        return None
    year, order = max(keys)
    sem = 1 if order < 2 else 2
    return (year, sem, order in (1.5, 2.5))


def prescribed_modules(cur: dict[str, Any]) -> list[dict[str, Any]]:
    """The modules a degree actually requires -- prescribed, not elective slots."""
    return [m for m in cur.get("modules", [])
            if m.get("type", "prescribed") not in _ELECTIVE_TYPES]


# --- Elective rule (data-driven) --------------------------------------------
# The elective requirement, as data so a programme may override it in its
# rules.electives block. Two independent conditions, both required:
#   required          : specific electives that must appear -- here, one Level-4
#                       8-credit School-of-Engineering elective. Each reserves a
#                       matching pass so it cannot also count toward the credits.
#   min_other_credits : further elective credits, any level, any college, ON TOP
#                       of the reserved ones (24). A "school" prefix (EN) marks
#                       the School of Engineering.
DEFAULT_ELECTIVE_RULE: dict[str, Any] = {
    "min_other_credits": 24,
    "required": [
        {"level": 4, "credits": 8, "school": "EN", "count": 1,
         "label": "Level-4 8-credit School of Engineering elective"},
    ],
}


def elective_rule(cur: dict[str, Any]) -> dict[str, Any]:
    r = ((cur.get("rules") or {}).get("electives")) or {}
    return {"min_other_credits": r.get("min_other_credits",
                                       DEFAULT_ELECTIVE_RULE["min_other_credits"]),
            "required": r.get("required", DEFAULT_ELECTIVE_RULE["required"]),
            "options": r.get("options")}


def _elective_info(code: str, credits: Any) -> dict[str, Any]:
    return {"code": code, "level": R.code_level(code), "credits": float(credits or 0)}


def _matches(e: dict[str, Any], req: dict[str, Any]) -> bool:
    if "level" in req and e["level"] != req["level"]:
        return False
    if "credits" in req and e["credits"] != float(req["credits"]):
        return False
    school = req.get("school")
    if school and not str(e["code"]).upper().startswith(str(school).upper()):
        return False
    return True


def electives_status(electives: list[dict[str, Any]], rule: dict[str, Any]
                     ) -> tuple[bool, str]:
    """Check electives against the rule. -> (ok, human note).

    Each `required` spec reserves matching electives; the remaining electives
    must then total at least `min_other_credits`.
    """
    pool = list(electives)
    missing: list[str] = []
    for req in rule.get("required", []):
        matched = [e for e in pool if _matches(e, req)]
        need = int(req.get("count", 1))
        if len(matched) < need:
            missing.append(f"need {req.get('label', 'a specific elective')}")
        for e in matched[:need]:
            pool.remove(e)
    other = sum(e["credits"] for e in pool)
    need_cr = float(rule.get("min_other_credits", 0))
    if other < need_cr:
        missing.append(f"{need_cr - other:.0f}cr short of {need_cr:.0f} further electives")
    ok = not missing
    return ok, ("yes" if ok else "REVIEW: " + "; ".join(missing))


def electives_from_tx(cur: dict[str, Any], tx: dict[str, Any]) -> list[dict[str, Any]]:
    """Passed transcript courses that are not prescribed modules -- the electives.
    A module paired with a prescribed one by an equivalence is core, never an elective."""
    core = tx.get("core_len")
    prescribed = {R.core_code(m["code"], core) for m in prescribed_modules(cur)}
    for pair in cur.get("equivalences") or []:
        codes = {R.core_code(c, core) for c in pair}
        if codes & prescribed:
            prescribed |= codes
    return [_elective_info(code, b.get("credits"))
            for code, b in tx.get("best", {}).items()
            if b["passed"] and code not in prescribed]


def br11_owed(cur: dict[str, Any], tx: dict[str, Any]) -> bool:
    """BR11 (D-HB-13): first registered in or after rules.br11.from_year and the
    module (EDSJ1CS) not yet passed."""
    br11 = (cur.get("rules") or {}).get("br11") or {}
    return bool(br11) and (tx.get("first_year") or 0) >= br11["from_year"] \
        and not R._has(tx, br11["module"])


def classify_completion(cur: dict[str, Any], tx: dict[str, Any],
                        exemptions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Return one student's completion picture: DC, DGOR, SHORT, REVIEW or None.
    `exemptions` (any kind, with or without credit) answer the isiZulu rule."""
    practical = {m["code"] for m in prescribed_modules(cur)
                 if R.is_practical_requirement(m)}

    outstanding: list[dict[str, Any]] = []
    for m in prescribed_modules(cur):
        if R._has(tx, m["code"]):
            continue
        b = R._best(tx, m["code"])
        outstanding.append({
            "code": m["code"], "name": m.get("name", ""),
            "credits": float(m.get("credits") or 0),
            "is_practical": m["code"] in practical,
            "attempted": bool(b),
            "mark": (b["mark"] if b else None)})

    academic_left = [o for o in outstanding if not o["is_practical"]]
    practical_left = [o for o in outstanding if o["is_practical"]]

    rule = elective_rule(cur)
    electives = electives_from_tx(cur, tx)
    electives_ok, elective_note = electives_status(electives, rule)
    # D-HB-6: only the programme's approved list (rules.electives.options)
    # completes a degree on its own. A pass off the list may be an elective the
    # Academic Leader approved (SE-BE14): if the degree needs it, a person decides.
    options = set(rule.get("options") or [])
    listed = [e for e in electives if not options or e["code"] in options]
    unlisted = [e["code"] for e in electives if e not in listed]

    # Completion requires the prescribed modules, the elective rule AND the
    # degree's credit total (D-HB-3, programme.total_credits; exemptions with
    # credit count, D-HB-2). With every prescribed module passed, the total is
    # their credits plus the elective passes. A student with every prescribed
    # module passed but short on the rest is SHORT: held off both lists, with
    # the reason shown. Anything still prescribed outstanding: no status.
    need = float((cur.get("programme") or {}).get("total_credits") or 0)
    total = (sum(float(m.get("credits") or 0) for m in prescribed_modules(cur))
             + sum(e["credits"] for e in electives))
    short: list[str] = []
    if not electives_ok:
        short.append("electives: " + elective_note.removeprefix("REVIEW: "))
    if total < need:
        short.append(f"{need - total:.0f} credits short of the {need:.0f}-credit total")
    # BR9: a Bachelor's needs an approved isiZulu module passed, or an
    # exemption from it. The ERS cannot show a mother-tongue speaker cleared by
    # the isiZulu department, so without either a person decides (REVIEW),
    # never an automatic DC (D-HB-5). The module list is the programme's.
    review: list[str] = []
    listed_total = total - sum(e["credits"] for e in electives if e["code"] in unlisted)
    if not short and (not electives_status(listed, rule)[0] or listed_total < need):
        review.append("REVIEW: electives not on the approved list ("
                      + ", ".join(sorted(unlisted)) + "): approved by the Academic Leader?")
    zulu = set(((cur.get("rules") or {}).get("isizulu") or {}).get("modules") or [])
    if zulu and not any(R._has(tx, z) for z in zulu) \
            and not zulu & {e.get("module_code") for e in exemptions or []}:
        review.append("REVIEW: isiZulu (BR9): mother-tongue student? "
                      "check with the isiZulu department")
    # BR11: a module every student first registered from a given year must pass
    # (Critical Social Justice, EDSJ1CS, from 2024). "First registered" is the
    # earliest year on this student's record; an articulation student's earlier
    # years may sit under another programme, so a miss goes to a person (REVIEW).
    if br11_owed(cur, tx):
        br11 = cur["rules"]["br11"]
        review.append(f"REVIEW: {br11['module']} (BR11) not passed: compulsory for students "
                      f"first registered from {br11['from_year']}")
    status: str | None = None
    if not academic_left:
        status = ("SHORT" if short else "REVIEW" if review
                  else "DC" if not practical_left else "DGOR")

    return {"status": status, "total_credits": total, "why": short + review,
            "outstanding": outstanding,
            "academic_outstanding": academic_left,
            "practical_outstanding": practical_left,
            "electives": electives,
            "electives_ok": electives_ok, "elective_note": elective_note}


def last_chance(cur: dict[str, Any], rows: list[dict[str, Any]],
                registered_later: set[str], band: list[float]) -> dict[str, list[str]]:
    """Chart C4's final-year test for RAFC (D-ERS-25). `rows` are the results up
    to the judged semester; `registered_later` the modules registered in a later
    block of the same calendar year. Each prescribed academic module still to pass
    is registered later (being taken now), special-exam eligible (failed with a
    best mark inside `band`, e.g. 45-49), or neither -- which blocks RAFC."""
    tx = R.index_transcript(_as_engine_rows(rows), equivalences=cur.get("equivalences"))
    later = {R.core_code(c) for c in registered_later}
    out: dict[str, list[str]] = {"special_exam": [], "blocking": []}
    for o in classify_completion(cur, tx)["academic_outstanding"]:
        if R.core_code(o["code"]) in later:
            continue
        ok = o["mark"] is not None and band[0] <= o["mark"] <= band[1]
        out["special_exam" if ok else "blocking"].append(o["code"])
    return out


def finishes_in_two_semesters(cur: dict[str, Any], tx: dict[str, Any], sem: int,
                              load: float | None) -> bool:
    """Can the degree be finished within two semesters, starting with semester
    `sem` (D-ERS-12, refined by D-ERS-27)? The prescribed academic credits
    outstanding in `sem` fit one normal `load`, the rest fit one more, and no
    outstanding module waits on an outstanding prerequisite unless that
    prerequisite runs in `sem` or in the module's own semester (taken at the same
    time, D-ERS-27). An unknown load or semester answers no."""
    if load is None:
        return False
    left = classify_completion(cur, tx)["academic_outstanding"]
    sem_of = {m["code"]: m.get("sem") for m in cur.get("modules", [])}
    now = sum(o["credits"] for o in left if sem_of.get(o["code"]) == sem)
    later = sum(o["credits"] for o in left) - now
    codes = {o["code"] for o in left}
    mod = {m["code"]: m for m in cur.get("modules", [])}
    waits = any(p in codes and (sem_of.get(p) is None
                                or sem_of.get(p) not in (sem, sem_of.get(c)))
                for c in codes for p in R.prereq_codes(mod.get(c, {})))
    return now <= load and later <= load and not waits


def probation_target(cur: dict[str, Any], rows: list[dict[str, Any]], sem: int,
                     target: float, load: float | None) -> float:
    """Chart C1's probation target for the judged semester (D-ERS-12).

    `rows` are the results BEFORE the judged semester. The target is `target`
    credits passed (56), or less when fewer prescribed academic credits are
    still outstanding in modules offered in semester `sem` -- but only when the
    degree can be finished within two semesters (finishes_in_two_semesters).
    Otherwise the full target -- and so too when nothing prescribed is
    outstanding this semester: a target of 0 would be met by passing nothing
    (D-ERS-16, pending)."""
    tx = R.index_transcript(_as_engine_rows(rows), equivalences=cur.get("equivalences"))
    left = classify_completion(cur, tx)["academic_outstanding"]
    sem_of = {m["code"]: m.get("sem") for m in cur.get("modules", [])}
    now = sum(o["credits"] for o in left if sem_of.get(o["code"]) == sem)
    if now <= 0 or now >= target or not finishes_in_two_semesters(cur, tx, sem, load):
        return float(target)
    return float(now)


def semester2_open_credits(cur: dict[str, Any], rows: list[dict[str, Any]],
                           load: float | None) -> float | None:
    """RISU's year-end route (D-ERS-24): credits of the first-year
    second-semester modules the student may now register (prerequisites met,
    a timetable clash included), capped at one normal `load`. `rows` are the
    results up to and including the first semester's supps.

    None (route silent) unless every module on record is a first-year
    semester-1 module of this rule file: an older curriculum or an advanced
    entrant is not the guide's first-year, and the engine does not guess."""
    rows = _as_engine_rows(rows)
    sem1 = {m["code"] for m in cur.get("modules", []) if m.get("year") == 1 and m.get("sem") == 1}
    if any(str(r.get("course_code") or r.get("code") or "") not in sem1 for r in rows):
        return None
    tx = R.index_transcript(rows, equivalences=cur.get("equivalences"))
    a = R.eval_advice(cur, tx)
    open_ = sum(m["credits"] for m in a["can_register"] + a["timetable_clash"]
                if m.get("year") == 1 and m.get("sem") == 2)
    return float(open_ if load is None else min(open_, load))


def viable_curriculum(cur: dict[str, Any], rows: list[dict[str, Any]],
                      after: tuple[int, int], need: float) -> dict[str, Any]:
    """When an FPMA student next has a viable curriculum: the first of the two
    semesters after `after` (year, semester) in which they may register at
    least `need` credits (56, D-ERS-43). Counted: prescribed modules offered in
    that semester (a year-long module in semester 1) whose prerequisites are
    met, a timetable clash included. For the second semester, the first
    semester's modules are taken as passed. Not counted: electives, and modules
    needing a concession (shown, for a person).
    -> {"year", "sem"} of the viable semester (None if neither), "credits" per
    semester tried, "concession" credits per semester."""
    tx_rows = _as_engine_rows(rows)
    y, s = after
    out: dict[str, Any] = {"year": None, "sem": None, "credits": [], "concession": []}
    sem_of = lambda m: 1 if m.get("year_long") else m.get("sem")
    for _ in range(2):
        y, s = (y, 2) if s == 1 else (y + 1, 1)
        a = R.eval_advice(cur, R.index_transcript(tx_rows, equivalences=cur.get("equivalences")))
        mods = [m for m in a["can_register"] + a["timetable_clash"] if sem_of(m) == s]
        got = sum(float(m.get("credits") or 0) for m in mods)
        out["credits"].append({"year": y, "sem": s, "credits": got})
        out["concession"].append(sum(float(m.get("credits") or 0)
                                     for m in a["concession_possible"] if sem_of(m) == s))
        if got >= need:
            return {**out, "year": y, "sem": s}
        tx_rows = tx_rows + [{"course_code": m["code"], "mark": 75, "result_code": "P"}
                             for m in mods]
    return out


def _as_engine_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Accept either engine-shaped rows (course_code, mark) or raw store rows
    (module_code, grade). The transcript index reads course_code/mark, so a row
    straight from the database must be mapped or every module reads as un-passed.
    """
    out = []
    for r in rows:
        if r.get("course_code") or r.get("code"):
            out.append(r)
        else:
            out.append({**r, "course_code": r.get("module_code", ""),
                        "mark": r.get("grade")})
    return out


def completion_lists(cur: dict[str, Any],
                     results_by_sn: dict[str, list[dict[str, Any]]],
                     bio: dict[str, dict[str, Any]] | None = None,
                     exemptions: dict[str, list[dict[str, Any]]] | None = None
                     ) -> dict[str, list[dict[str, Any]]]:
    """Run every student and split into the DC and DGOR admin lists, plus HELD:
    every prescribed module passed but not complete, with the reason (`why`).
    `exemptions` (per student) count as passes with credit (D-HB-2)."""
    bio = bio or {}
    exemptions = exemptions or {}
    rule = elective_rule(cur)
    practical_core = {R.core_code(m["code"]) for m in prescribed_modules(cur)
                      if R.is_practical_requirement(m)}
    presc_core = {R.core_code(m["code"]) for m in prescribed_modules(cur)}
    dc: list[dict[str, Any]] = []
    dgor: list[dict[str, Any]] = []
    held: list[dict[str, Any]] = []
    for sn, rows in results_by_sn.items():
        own = _as_engine_rows(rows) + exempt_passes(exemptions.get(sn))
        tx = R.index_transcript(own, equivalences=cur.get("equivalences"))
        c = classify_completion(cur, tx, exemptions.get(sn))
        if c["status"] is None:
            continue
        b = bio.get(sn, {})
        name = f"{b.get('surname','')}, {b.get('name','')}".strip(", ")
        electives = c["elective_note"]
        if c["status"] not in ("DC", "DGOR"):
            held.append({"student_number": sn, "name": name,
                         "plan_code": b.get("plan_code", ""), "status": c["status"],
                         "degree_credits": round(c["total_credits"]),
                         "electives_ok": electives, "why": "; ".join(c["why"])})
            continue
        # The period the degree (or, for DGOR, the coursework) was completed.
        exclude = practical_core if c["status"] == "DGOR" else set()
        per = completion_period(rows, presc_core, exclude, rule, tx.get("core_len"))
        year, sem, supp = per if per else ("", "", False)
        base = {"student_number": sn, "name": name,
                "plan_code": b.get("plan_code", ""),
                "completed_year": year, "completed_semester": sem,
                "completed": (f"{year} S{sem}" + (" (supp)" if supp else "")) if per else "",
                "gpa": round(tx.get("gpa_passed", tx["gpa"])),
                "credits_passed": round(tx["credits_passed"]),
                "electives_ok": electives,
                # What the DC form ticks (dc_form.py): the same reading as above.
                "passed": [m["code"] for m in prescribed_modules(cur) if R._has(tx, m["code"])],
                "elective_passes": c["electives"]}
        if c["status"] == "DC":
            dc.append({**base, "note": "all prescribed modules passed"})
        else:
            left = "; ".join(f"{o['code']} {o['name']}" for o in c["practical_outstanding"])
            dgor.append({**base, "outstanding": left,
                         "note": "only a practical requirement outstanding"})
    # Newest completions first, then by name.
    order = lambda r: (-(r["completed_year"] or 0), -(r["completed_semester"] or 0), r["name"].lower())
    dc.sort(key=order)
    dgor.sort(key=order)
    held.sort(key=lambda r: r["name"].lower())
    return {"DC": dc, "DGOR": dgor, "HELD": held}


_DG_FIELDS = ["student_number", "name", "plan_code", "completed_year",
              "completed_semester", "completed", "gpa",
              "credits_passed", "electives_ok", "note"]
_DGOR_FIELDS = ["student_number", "name", "plan_code", "completed_year",
                "completed_semester", "completed", "gpa",
                "credits_passed", "electives_ok", "outstanding", "note"]
# HELD: every prescribed module passed, not on either list -- with the reason.
_HELD_FIELDS = ["student_number", "name", "plan_code", "status", "degree_credits", "why"]


def export_completion(rows: list[dict[str, Any]], path: str,
                      dgor: bool = False, fields: list[str] | None = None,
                      held: bool = False) -> Path:
    """Write one list to CSV for the administrator to capture."""
    if fields is None and held:
        fields = _HELD_FIELDS
    if fields is None:
        want_dgor = dgor or bool(rows and "outstanding" in rows[0])
        fields = _DGOR_FIELDS if want_dgor else _DG_FIELDS
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return out


def main() -> None:
    import sys
    from programme_loader import load_programme
    from data_loaders import load_results
    yaml_path = sys.argv[1] if len(sys.argv) > 1 else "../programmes/civil.yaml"
    csv_path = sys.argv[2] if len(sys.argv) > 2 else "../data/ers_data.csv"
    cur = load_programme(yaml_path)
    results = load_results(csv_path)
    lists = completion_lists(cur, results)
    print(f"{cur['programme']['name']}: "
          f"{len(lists['DC'])} degree-complete (DC), "
          f"{len(lists['DGOR'])} practical-outstanding (DGOR)")


if __name__ == "__main__":
    main()
