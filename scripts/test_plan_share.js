#!/usr/bin/env node
/* Checks for the share link and the email checker. Synthetic students only.
     node scripts/test_plan_share.js */
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const { execFileSync } = require("child_process");

const html = fs.readFileSync(path.join(__dirname, "..", "explorer.html"), "utf8");
const PAYLOAD = JSON.parse(/const PAYLOAD = (.*);\n/.exec(html)[1]);
const PARITY = JSON.parse(/const PARITY  = (.*);\n/.exec(html)[1]);
const ctx = vm.createContext({});
for(const f of ["ra_engine.js", "plan_share.js"])
  vm.runInContext(fs.readFileSync(path.join(__dirname, f), "utf8"), ctx);
const {RA, PLAN} = ctx;
// Objects made inside the vm compare by value, not by prototype.
const same = (a, b) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b));

// 1. The page's engine still agrees with reg_advisor's Python engine.
let bad = 0, total = 0;
for(const [code, cases] of Object.entries(PARITY)){
  const p = PAYLOAD.programmes[code];
  for(const c of cases){
    const adv = RA.adviseAll(p.modules, PLAN.transcript(RA, p, c.marks, 1, 0), p.rules, PAYLOAD.timetable);
    for(const m of p.modules){
      if(!adv[m.code]) continue;
      total++;
      if(adv[m.code].verdict !== (c.buckets[m.code] || "cannot_register")) bad++;
    }
  }
}
assert.strictEqual(bad, 0, `parity: ${bad}/${total} verdicts differ`);

// 2. A plan survives the link, and nothing else rides along.
const st = {prog:"ENG-CIVIL", year:1, sems:1,
            marks:{MATH131:62, PHYS151:44, CHEM181:70}, plan:["MATH141", "PHYS151"], picks:{}};
const link = "https://example.org/explorer.html#" + PLAN.encode(st);
const back = PLAN.decode("Hi, my plan is " + link + " thanks", PAYLOAD);
same(Object.entries(back.marks).sort(), Object.entries(st.marks).sort());
same(back.plan.sort(), st.plan.sort());
assert.strictEqual(back.problems.length, 0);

// 3. Rubbish in the link is dropped and reported, never guessed.
const junk = PLAN.decode("#v=1&p=ENG-CIVIL&y=1&s=1&m=MATH131:150,FAKE101:60&r=NOPE999&e=", PAYLOAD);
same(junk.marks, {});
same(junk.plan, []);
assert.strictEqual(junk.problems.length, 3);
assert.strictEqual(PLAN.decode("no plan here", PAYLOAD), null);
// A link re-wrapped by Gmail still reads the same.
const wrapped = "https://www.google.com/url?q=" + link.replace(/=/g, "%3D").replace(/&/g, "%26") + "&source=gmail";
same(Object.entries(PLAN.decode(wrapped, PAYLOAD).marks).sort(), Object.entries(st.marks).sort());

// 4. The report calls a failed module a repeat and warns the marks are unverified.
const text = PLAN.report(RA, PAYLOAD, back, link);
assert.ok(/PHYS151 .*mark 44.*May register \(repeat/.test(text), text);
assert.ok(text.includes("not checked against the official record"));
// BR11 (reg_advisor D-HB-13): the plan reminds the student about EDSJ1CS.
assert.ok(/REMINDER: .*EDSJ1CS.*first registered in 2024 or later/.test(text), text);

// 5. The command-line checker gives the same report as the page.
const cli = execFileSync("node", [path.join(__dirname, "check_plan.js"), link], {encoding:"utf8"});
assert.strictEqual(cli.trim(), PLAN.report(RA, PAYLOAD, back, null).trim());

console.log(`ok: parity ${total - bad}/${total}, link round-trip, bad input, report, checker`);
