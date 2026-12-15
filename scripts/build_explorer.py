#!/usr/bin/env python3
"""Build the explorer from reg_advisor's programme YAMLs — one source of truth.

    python scripts/build_explorer.py [PROGRAMMES_DIR] [OUT.html]

Defaults: reads every ``*.yaml`` under ``programmes/`` and writes
``explorer.html``. The page carries only the public curriculum and rules -- no
student data -- so it is safe to commit and to send on.

reg_advisor is the source of truth. Copy its ``programmes/*.yaml`` into this
folder whenever they change; the engine logic lives, copied once, under
``scripts/_ra/``. This script loads each programme through reg_advisor's loader,
embeds the curriculum and concession rules unchanged, and -- the important part
-- computes parity cases with reg_advisor's *engine*. The page re-runs them
through its JavaScript mirror (ra_engine.js) and reports agreement in the footer.
If the mirror ever drifts from the engine, the footer chip goes red.
"""
from __future__ import annotations

import json
from datetime import date
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RA = ROOT / "scripts" / "_ra"          # vendored reg_advisor engine (copied once)
if not RA.exists():
    sys.exit(f"reg_advisor engine not found at {RA}")
sys.path.insert(0, str(RA))

import programme_loader as pl          # noqa: E402  (from the submodule)
import regadvisor_engine as eng        # noqa: E402

TEMPLATE = Path(__file__).with_name("explorer_template.html")
ENGINE_JS = Path(__file__).with_name("ra_engine.js")
PLAN_JS = Path(__file__).with_name("plan_share.js")
PROMPT_TEMPLATE = Path(__file__).with_name("chatbot_prompt_template.txt")
START_TEMPLATE = Path(__file__).with_name("start_template.html")   # builds index.html

# Where students send questions. Printed on the public help page and in the
# chatbot instructions, so change it here and rebuild.
CONTACT = {
    "EMAIL": "justin.j.pringle@gmail.com",
    "CC": "pringlej@ukzn.ac.za",
    "SUBJECT": "CE-REG 2027",
    "NAME": "Prof Justin Pringle, Programme Coordinator, Civil Engineering",
    # The link students are given: the start page (index.html), which walks them
    # through the steps and opens the explorer. Plan links stay on explorer.html.
    "START": "https://justinpringle.github.io/ce-registration-advisor/",
    "EXPLORER": "https://justinpringle.github.io/ce-registration-advisor/explorer.html",
    # The Faculty (CAES) form for concession and registration requests.
    "CAES_FORM": "https://forms.cloud.microsoft/Pages/ResponsePage.aspx?id=1idoItCpDUeMFbFGsBktUQlRSs1yoBlEoN97kM2z_aZUNkw2Q1laNzAxRFVNU1BMTTNQMkhDQk5XUC4u",
}

# The module catalogue (name, credits, level per module) is generated upstream by
# reg_advisor's scripts/build_catalogue.py from the ITS extract and vendored here
# alongside the programme YAMLs. The path is passed to the loader EXPLICITLY:
# the loader's own default resolves relative to itself, which under scripts/_ra/
# points at a directory that does not exist, and a missing catalogue is a silent
# fallback -- every module would quietly take its facts from the programme file,
# or zero where the programme file no longer states them. Absent catalogue is a
# build failure here, not a degraded page.
CATALOGUE = ROOT / "catalogue" / "modules.yaml"
# The lecture timetable (periods per module per semester), generated upstream by
# reg_advisor's scripts/build_timetable.py and vendored beside the catalogue.
# Passed explicitly for the same reason: the loader's default would miss it, and
# a missing timetable is silent -- the clash rule would simply never fire.
TIMETABLE = ROOT / "catalogue" / "timetable.yaml"

PROFILES = [
    {},
    {"CHEM181": 80, "ENCH1TC": 80, "ENME1DR": 80, "MATH131": 42,
     "MATH132": 80, "PHYS151": 80},
    {"ENME1DR": 48},
    {"MATH131": 80, "MATH132": 80, "MATH141": 80, "MATH142": 80,
     "PHYS151": 80, "PHYS152": 80, "CHEM181": 80, "CHEM191": 80,
     "ENME1DR": 80, "ENME1EM": 80, "ENCV1ED": 80},
    # Augmented twins only. Exercises the equivalences path through the derived
    # preceding_core gate: MATH160 must satisfy a gate written on MATH131.
    {"MATH160": 70, "MATH161": 70, "PHYS160": 70, "PHYS163": 70,
     "ENCH160": 70, "ENME160": 70, "ENAG160": 70, "ENAG161": 70},
    # One mark below the pass line among otherwise strong results: separates the
    # all-attempts mean from the passed-mark mean (gpa vs gpa_passed) at the
    # concession gate.
    {"CHEM181": 78, "ENCH1TC": 78, "ENME1DR": 78, "MATH131": 30,
     "MATH132": 78, "PHYS151": 78, "CHEM191": 76, "MATH141": 76},
    # Timetable clash (TTC-v1). MATH141 (L1) is still outstanding and open, and
    # ENCV3G1 is passed, so ENCV3G2 (L3) is open too -- both meet in block F in
    # semester 2, and the higher level must give way.
    {"MATH131": 60, "ENCV3G1": 70},
]


def programme_payload(cur: dict) -> dict:
    prog = cur.get("programme", {})
    rules = cur.get("rules") or {}
    ers = (rules.get("ers") or {})
    progression = {str(k): v for k, v in (ers.get("progression") or {}).items()}
    modules = [
        {
            "code": m["code"], "name": m.get("name", m["code"]),
            "credits": m.get("credits", 0),
            "year": m.get("year", 0), "sem": m.get("sem", 0),
            "prereqs": m.get("prereqs") or [],
            "coreqs": m.get("coreqs") or [],
            "isDp": bool(m.get("is_dp")),
            "type": m.get("type", "prescribed"),
            "choice": m.get("choice") or None,
            # The engine's level, not the code's first digit: the clash rule
            # keeps the lower level, so the page must rank modules as it does.
            "level": eng.module_level(cur, m["code"]),
        }
        for m in cur.get("modules", [])
    ]
    equivalences = [[a, b] for a, b in (cur.get("equivalences") or [])]
    return {
        "code": prog.get("code", "PROG"),
        "name": prog.get("name", prog.get("code", "Programme")),
        "stream": "augmented" if "augment" in prog.get("name", "").lower() else "mainstream",
        "passMark": 50,
        # concession drives the verdict; credit_cap and electives are read only by
        # the printed advisory record, which states the load and elective rules
        # the student's plan is measured against.
        # The finalist route is NOT shipped to the page. It is a coordinator
        # decision and the page must not publish the rule; all the page carries
        # is the list of codes whose blocked message refers the student on.
        "refer": sorted((rules.get("finalist") or {}).get("applies_to") or []),
        # credit_cap is gone: no standing is capped, and the probation minimum
        # that replaced it is a coordinator decision (it depends on the
        # completion route), so the page does not carry it either.
        "rules": {"concession": (rules.get("concession") or {}),
                  "electives": (rules.get("electives") or {}),
                  "timetable": (rules.get("timetable") or {}),
                  # BR11 (reg_advisor D-HB-13): the compulsory 0-credit module; the
                  # plan text reminds the student, who knows their own first year.
                  "br11": (rules.get("br11") or {})},
        "progression": progression,
        "equivalences": equivalences,
        "modules": modules,
    }


def parity_for(cur: dict) -> list[dict]:
    # Parity compares the page against the engine UNDER THE PAGE'S RULE SET.
    # The finalist route is deliberately not shipped (see programme_payload),
    # so it is dropped here too -- otherwise Python would judge the capstones
    # by a rule the page does not have and every finalist case would read as a
    # parity failure rather than the intended difference.
    cur = {**cur, "rules": {k: v for k, v in (cur.get("rules") or {}).items()
                            if k != "finalist"}}
    eq = [(a, b) for a, b in (cur.get("equivalences") or [])]
    mods = cur.get("modules", [])
    by_code = {m["code"]: m for m in mods}
    cases = []
    for prof in PROFILES:
        res = [{"course_code": k, "mark": v, "credits": by_code.get(k, {}).get("credits", 0)}
               for k, v in prof.items()]
        tx = eng.index_transcript(res, equivalences=eq)
        adv = eng.eval_advice(cur, tx)
        buckets = {}
        for bucket in ("can_register", "concession_possible", "cannot_register",
                       "needs_review", "timetable_clash", "passed"):
            for m in adv[bucket]:
                buckets[m["code"]] = bucket
        cases.append({"marks": prof, "gpa": tx["gpa"],
                      "gpa_passed": tx.get("gpa_passed", tx["gpa"]),
                      "buckets": buckets})
    return cases


def prereq_text(term) -> str:
    """One readable line per prerequisite expression (mirrors the page's prereqSummary)."""
    if term is None:
        return ""
    if isinstance(term, str):
        return term
    if isinstance(term, list):
        return " and ".join(filter(None, (prereq_text(t) for t in term)))
    if "all" in term:
        if len(term["all"]) > 6:
            return f"all {len(term['all'])} preceding core modules"
        return " and ".join(filter(None, (prereq_text(t) for t in term["all"])))
    if "any" in term:
        return "(" + " or ".join(prereq_text(t) for t in term["any"]) + ")"
    if "any_n" in term:
        return f"{term['any_n']} of (" + ", ".join(prereq_text(t) for t in term["of"]) + ")"
    if "code" in term:
        if term.get("soft"):
            return f"{term['code']} (recommended)"
        return f"{term['code']} (mark of at least {term['min_mark']})" if term.get("min_mark") is not None else term["code"]
    if "min_year" in term:
        return f"in year {term['min_year']} or later"
    if "min_sem" in term:
        return f"{term['min_sem']} or more semesters registered"
    if "min_credits" in term:
        lvl = f" at level {term['level']}" if term.get("level") is not None else ""
        return f"at least {term['min_credits']} credits{lvl}"
    if "review" in term:
        return "coordinator decides"
    return ""


def br11_note(b: dict) -> str:
    """The BR11 reminder, worded once for the chatbot (plan_share.js says the same)."""
    return (f"{b.get('name', b['module'])} ({b['module']}, 0 credits) is compulsory for every student "
            f"first registered in {b['from_year']} or later, and needed to graduate. A student who "
            f"has not passed it should register for it.")


def write_student_files(payload: dict, out_dir: Path) -> None:
    """The chatbot instructions and the start page, from the same payload as the page.

    The start page (index.html) is the only copy of the student steps. help.html is
    kept as a forwarder so old links and bookmarks still land on it."""
    blocks = []
    for p in payload["programmes"].values():
        rows = [f"PROGRAMME: {p['name']} (code {p['code']})",
                "Code | Module | Credits | Placement | Level | Prerequisites"]
        for m in p["modules"]:
            place = ("Augmented year" if m["year"] == 0 else f"Year {m['year']}") + f" Sem {m['sem']}"
            kind = " (DP, no credit)" if m["isDp"] else (" (elective slot)" if m["type"] == "elective" else "")
            pre = "; ".join(filter(None, (prereq_text(t) for t in m["prereqs"]))) or "none"
            rows.append(f"{m['code']} | {m['name']}{kind} | {m['credits']} | {place} | {m['level']} | {pre}")
        c = p["rules"].get("concession") or {}
        if c:
            rows.append(f"Concession rule: a module may show 'concession possible' when the student is at most "
                        f"{c.get('max_missing', 1)} prerequisite short, sat that prerequisite with at least "
                        f"{c.get('prereq_floor')}%, and the average of passed modules is at least {c.get('min_gpa')}. "
                        f"It is an application an academic decides, never automatic.")
        opts = (p["rules"].get("electives") or {}).get("options") or []
        if opts:
            rows.append("Approved electives: " + ", ".join(
                f"{o} {payload['electiveCatalogue'].get(o, {}).get('name', '')}".strip() for o in opts))
        if p.get("refer"):
            rows.append("Arranged with the Programme Coordinator (the tool does not decide): " + ", ".join(p["refer"]))
        if p["rules"].get("br11"):
            rows.append(br11_note(p["rules"]["br11"]))
        blocks.append("\n".join(rows))

    fill = dict(CONTACT, BUILT=date.today().isoformat(), MODULES="\n\n".join(blocks),
                PROGRAMMES=", ".join(p["name"] for p in payload["programmes"].values()))
    for template, name in ((PROMPT_TEMPLATE, "chatbot_prompt.txt"), (START_TEMPLATE, "index.html")):
        text = template.read_text()
        for k, v in fill.items():
            text = text.replace("{{" + k + "}}", v)
        (out_dir / name).write_text(text)
    (out_dir / "help.html").write_text(HELP_FORWARD)


# help.html was the old help page; it now forwards to the start page.
HELP_FORWARD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>2027 registration: start here</title>
<meta http-equiv="refresh" content="0; url=index.html">
</head><body style="font:16px sans-serif;padding:24px">
<p>This page has moved: <a href="index.html">2027 registration: start here</a>.</p>
</body></html>
"""


def main(argv: list[str]) -> int:
    src = Path(argv[1]) if len(argv) > 1 else (ROOT / "programmes")
    dest = Path(argv[2]) if len(argv) > 2 else (ROOT / "explorer.html")

    yamls = sorted(src.glob("*.yaml"))
    if not yamls:
        sys.exit(f"no programme YAMLs under {src}")
    if not CATALOGUE.exists():
        sys.exit(f"module catalogue not found at {CATALOGUE}\n"
                 f"Copy it from reg_advisor (catalogue/modules.yaml) — the "
                 f"programme YAMLs no longer carry module facts of their own.")
    if not TIMETABLE.exists():
        sys.exit(f"timetable not found at {TIMETABLE}\n"
                 f"Run scripts/vendor_sync.py — without it the page would advise "
                 f"students to register modules that meet at the same time.")

    # Mainstream first: the page opens on the first key, and alphabetical file
    # order would otherwise land every student on the augmented programme.
    timetable = pl.load_timetable(str(TIMETABLE))
    loaded = [(y, pl.load_programme(str(y), catalogue=str(CATALOGUE), timetable=timetable))
              for y in yamls]
    loaded.sort(key=lambda pair: (
        "augment" in (pair[1].get("programme", {}).get("name", "").lower()),
        pair[0].name))

    programmes, parity = {}, {}
    for _y, cur in loaded:
        pay = programme_payload(cur)
        programmes[pay["code"]] = pay
        parity[pay["code"]] = parity_for(cur)

    # Facts for every module named on a programme's approved elective list, so
    # the page can show the student a real name and credit value for a choice
    # that is not a curriculum slot. Only the listed codes travel -- the page
    # carries the elective list, not the whole university catalogue.
    cat = pl.load_catalogue(str(CATALOGUE))
    wanted = {c for p in programmes.values()
              for c in ((p["rules"].get("electives") or {}).get("options") or [])}
    # The catalogue holds every listed elective ITS offers this year (reg_advisor's
    # build_catalogue --programmes). A listed code missing from it is not offered,
    # so a student cannot register it: leave it off the page, and say so loudly.
    missing = sorted(c for c in wanted if c not in cat)
    if missing:
        print(f"WARNING: not offered this year (absent from the catalogue), left off "
              f"the elective lists: {', '.join(missing)}")
        wanted -= set(missing)
        for p in programmes.values():
            el = p["rules"].get("electives") or {}
            el["options"] = [c for c in el.get("options") or [] if c not in missing]
    elective_catalogue = {
        c: {"name": cat[c].get("name", c), "credits": cat[c].get("credits", 0),
            "level": cat[c].get("level"), "blocks": cat[c].get("blocks") or [1, 2]}
        for c in sorted(wanted)}

    payload = {"programmes": programmes,
               "electiveCatalogue": elective_catalogue,
               # {sem: {code: {block, periods}}} -- lecture periods only, the
               # public School timetable; the rule that reads it is per programme.
               "timetable": {str(sem): {c: {"block": v["block"],
                                            "periods": sorted(v["periods"])}
                                        for c, v in sorted(mods.items())}
                             for sem, mods in sorted(timetable.items())},
               "source": "reg_advisor (submodule) — single source of truth"}

    html = TEMPLATE.read_text()
    html = html.replace("/*__RA_ENGINE__*/", ENGINE_JS.read_text())
    html = html.replace("/*__PLAN_SHARE__*/", PLAN_JS.read_text())
    html = html.replace("/*__PAYLOAD__*/null", json.dumps(payload))
    html = html.replace("/*__PARITY__*/null", json.dumps(parity))
    dest.write_text(html)

    write_student_files(payload, dest.parent)

    total = sum(len(p["modules"]) for p in programmes.values())
    print(f"Wrote {dest} — {len(programmes)} programme(s), {total} modules, "
          f"{len(elective_catalogue)} elective options, "
          f"parity from reg_advisor engine over {len(PROFILES)} profiles each.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
