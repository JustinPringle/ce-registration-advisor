/* plan_share.js — a student's plan as a short link, and as plain text.

   One file, used in two places so they can never disagree:
     - the explorer page ("Copy my plan" button, and opening a shared link);
     - scripts/check_plan.js, which re-checks a plan pasted into an email.

   The link carries the programme, year and semesters, marks, the modules
   ticked for the plan and any elective picks. It never carries a name or
   student number. Verdicts are not stored in the link: whoever opens it
   recomputes them with the engine, so an edited link cannot claim a verdict
   the rules do not give.

   Plain script (assigned onto window / globalThis), like ra_engine.js. */
(function(root){
"use strict";

var VERSION = "1";

/* ---- link ------------------------------------------------------------- */
function encode(st){
  var m = Object.keys(st.marks).sort().map(function(c){ return c + ":" + st.marks[c]; });
  var e = Object.keys(st.picks || {}).sort().map(function(c){ return c + ":" + st.picks[c]; });
  return ["v=" + VERSION, "p=" + st.prog, "y=" + st.year, "s=" + st.sems,
          "m=" + m.join(","), "r=" + st.plan.slice().sort().join(","),
          "e=" + e.join(",")].join("&");
}

/* Finds a plan code anywhere in a piece of text (a URL, an email body) and
   reads it. Unknown codes and impossible marks are dropped and listed in
   `problems`, never guessed at. Returns null if there is no plan code. */
function decode(text, payload){
  // Mail programs often re-wrap links, turning "=" "&" "#" ":" "," into %3D %26 %23 %3A %2C.
  text = String(text || "").replace(/%(3D|26|23|3A|2C)/gi, function(m){ return decodeURIComponent(m); });
  var hit = /v=1&p=[^\s#<>"']+/.exec(text);
  if(!hit) return null;
  var kv = {};
  hit[0].split("&").forEach(function(part){
    var i = part.indexOf("=");
    if(i > 0) kv[part.slice(0, i)] = decodeURIComponent(part.slice(i + 1));
  });
  var problems = [];
  var p = payload.programmes[kv.p];
  if(!p) return {problems:["unknown programme '" + kv.p + "'"], prog:null};
  var known = {}; p.modules.forEach(function(x){ known[x.code] = x; });
  var list = function(s){ return (s || "").split(",").filter(Boolean); };

  var marks = {};
  list(kv.m).forEach(function(pair){
    var a = pair.split(":"), code = a[0], v = Number(a[1]);
    if(!known[code]) problems.push("mark for " + code + " ignored: not in this programme");
    else if(!(v >= 0 && v <= 100) || a[1] === "") problems.push("mark for " + code + " ignored: '" + a[1] + "' is not 0-100");
    else marks[code] = v;
  });
  var plan = list(kv.r).filter(function(code){
    if(known[code]) return true;
    problems.push("plan entry " + code + " ignored: not in this programme"); return false;
  });
  var picks = {};
  var opts = ((p.rules || {}).electives || {}).options || [];
  list(kv.e).forEach(function(pair){
    var a = pair.split(":");
    if(known[a[0]] && opts.indexOf(a[1]) >= 0) picks[a[0]] = a[1];
    else problems.push("elective pick " + pair + " ignored: not an approved option");
  });
  var int = function(s, lo, hi){ var n = parseInt(s, 10); return n >= lo && n <= hi ? n : null; };
  var year = int(kv.y, 0, 9), sems = int(kv.s, 0, 20);
  if(year == null || sems == null) problems.push("year or semesters missing from the link");
  return {prog:kv.p, year:year == null ? 1 : year, sems:sems == null ? 0 : sems,
          marks:marks, plan:plan, picks:picks, problems:problems};
}

/* ---- verdicts ---------------------------------------------------------- */
/* The same transcript the page builds: reg_advisor's index plus the year and
   semester context. */
function transcript(RA, p, marks, year, sems){
  var mm = {}; p.modules.forEach(function(m){ mm[m.code] = m; });
  var t = RA.indexMarks(marks, mm, p.passMark == null ? 50 : p.passMark, p.equivalences, 7);
  t.year_of_study = year;
  t.semestersRegistered = sems;
  t.semesters_registered = sems;
  return t;
}

var ELECTIVE_TYPES = {elective:1, free_elective:1, core_elective:1};

var OUTCOME = {
  passed:              "Passed",
  can_register:        "May register",
  concession_possible: "Concession possible (one requirement short; you apply, an academic decides)",
  needs_review:        "Review: see the coordinator",
  cannot_register:     "Blocked",
  timetable_clash:     "Timetable clash: take the lower-level module first",
  elective:            "Elective"
};

/* The capstone gate's rule names every earlier core module (about 40 codes).
   When the full rule is too long to read, show only what the engine says is
   still missing. Short rules are shown in full. */
var LONG_REASON = 110;
function reason(r){
  if(!r) return "";
  if(r.clash) return r.clash.reason;
  var missing = (r.pc && r.pc.missing) || [];
  if(r.pc && r.pc.unmet && r.pc.unmet.length){
    var full = r.pc.unmet.join("; ");
    return (full.length > LONG_REASON && missing.length) ? "still needed: " + missing.join(", ") : full;
  }
  if(missing.length) return "outstanding: " + missing.join(", ");
  return "";
}

/* ---- the plain-text report ------------------------------------------ */
function report(RA, payload, st, link){
  var p = payload.programmes[st.prog];
  var pass = p.passMark == null ? 50 : p.passMark;
  var mm = {}; p.modules.forEach(function(m){ mm[m.code] = m; });
  var t = transcript(RA, p, st.marks, st.year, st.sems);
  var adv = RA.adviseAll(p.modules, t, p.rules || {}, payload.timetable);
  var refer = p.refer || [];
  var cat = payload.electiveCatalogue || {};
  var twin = function(code){
    var hit = (p.equivalences || []).find(function(x){ return x[0] === code; });
    return hit ? hit[1] : null;
  };
  var gpa = t.gpa_passed != null ? t.gpa_passed : (t.gpa || 0);

  var line = function(code){
    var m = mm[code], r = adv[code], mk = st.marks[code];
    var name = m.name, out, why = "";
    if(ELECTIVE_TYPES[m.type]){
      var pick = st.picks[code];
      out = pick ? "Elective: chose " + pick + " (" + ((cat[pick] || {}).name || pick) + ")"
                 : "Elective: not chosen yet";
    } else {
      out = OUTCOME[r.verdict] || r.verdict;
      if(r.verdict === "can_register" && r.repeat) out = "May register (repeat; failed before)";
      if(r.verdict === "cannot_register" && refer.indexOf(code) >= 0)
        out = "Arranged with the Programme Coordinator";
      if(r.verdict !== "can_register" && r.verdict !== "passed") why = reason(r);
      if(mk != null && mk < pass && twin(code))
        why = "the augmented module is not offered again: register " + twin(code) + " instead";
    }
    return "  " + code + "  " + name + " (" + m.credits + " cr, "
      + (m.year === 0 ? "Aug" : "Y" + m.year) + " S" + m.sem
      + (mk != null ? ", mark " + mk : "") + "): " + out + (why ? ". " + why : "");
  };

  var seen = {}, planCr = 0;
  st.plan.forEach(function(c){
    var m = mm[c]; if(m.choice){ if(seen[m.choice]) return; seen[m.choice] = 1; }
    planCr += m.credits || 0;
  });
  var open = p.modules.filter(function(m){
    var r = adv[m.code];
    return r && st.plan.indexOf(m.code) < 0
        && (r.verdict === "can_register" || r.verdict === "concession_possible");
  }).map(function(m){ return m.code; });
  var stopped = p.modules.filter(function(m){
    var r = adv[m.code];
    return r && (r.verdict === "cannot_register" || r.verdict === "needs_review"
                 || r.verdict === "timetable_clash");
  }).length;

  var out = [];
  out.push("CE REGISTRATION PLAN: " + p.name);
  if(link) out.push("Open in the explorer: " + link);
  out.push("Year of study " + st.year + ", semesters registered " + st.sems
    + ". Credits passed " + (t.credits_passed || 0)
    + ". Average of passed modules " + (Object.keys(st.marks).length ? Math.round(gpa) : "none entered") + ".");
  out.push("Marks were typed in by the student and are not checked against the official record.");
  out.push("");
  out.push("MY REGISTRATION PLAN: " + st.plan.length + " modules, " + planCr + " credits");
  if(st.plan.length) st.plan.forEach(function(c){ out.push(line(c)); });
  else out.push("  (nothing ticked yet)");
  out.push("");
  out.push("ALSO OPEN TO ME, NOT IN MY PLAN");
  if(open.length) open.forEach(function(c){ out.push(line(c)); });
  else out.push("  (none)");
  out.push("");
  out.push(stopped + " other modules are blocked for now (prerequisites, a timetable clash, or a coordinator decision).");
  var b = (p.rules || {}).br11;
  if(b && b.module){
    out.push("");
    out.push("REMINDER: " + (b.name || b.module) + " (" + b.module + ", 0 credits) is compulsory for every student"
      + " first registered in " + b.from_year + " or later, and needed to graduate. If that is you and you have"
      + " not passed it, register for it.");
  }
  out.push("Advisory only. This is not a registration; final registration is subject to Faculty approval.");
  return out.join("\n");
}

root.PLAN = {encode:encode, decode:decode, transcript:transcript, report:report, reason:reason};
})(typeof window !== "undefined" ? window : globalThis);
