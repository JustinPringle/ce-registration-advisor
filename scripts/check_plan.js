#!/usr/bin/env node
/* Re-check a student's plan with the page's own engine.

     node scripts/check_plan.js "<text containing an explorer link>"
     pbpaste | node scripts/check_plan.js

   Reads the curriculum from the built explorer.html (so it answers exactly as
   the published page does) and prints the same plain-text report as the
   page's "Copy my plan" button, with any ignored parts of the link listed
   first. Exit code 2 if the text holds no plan link. */
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const root = path.resolve(__dirname, "..");
const html = fs.readFileSync(path.join(root, "explorer.html"), "utf8");
const hit = /const PAYLOAD = (.*);\n/.exec(html);
if(!hit) { console.error("explorer.html has no PAYLOAD: rebuild it with scripts/build_explorer.py"); process.exit(1); }
const PAYLOAD = JSON.parse(hit[1]);

const ctx = vm.createContext({});
for(const f of ["ra_engine.js", "plan_share.js"])
  vm.runInContext(fs.readFileSync(path.join(__dirname, f), "utf8"), ctx);
const {RA, PLAN} = ctx;

const input = process.argv.length > 2 ? process.argv.slice(2).join(" ") : fs.readFileSync(0, "utf8");
const st = PLAN.decode(input, PAYLOAD);
if(!st) { console.log("NO PLAN LINK FOUND"); process.exit(2); }
if(!st.prog) { console.log("PLAN LINK UNREADABLE: " + st.problems.join("; ")); process.exit(2); }
if(st.problems.length) console.log("IGNORED: " + st.problems.join("; ") + "\n");
console.log(PLAN.report(RA, PAYLOAD, st, null));
