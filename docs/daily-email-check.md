# The daily student-email check: how it works

This explains the automatic job that drafts replies to student registration emails.
You do not need to know any programming to use it. Where you need to type a command,
the exact text is given; copy it into the **Terminal** app (or into Claude Code with a
`!` in front) and press Enter.

## What it does, in one paragraph

Every morning at **7:30** your Mac checks your Gmail for new emails whose subject starts
with **CE-REG 2027**. For each new one it re-checks the student's plan with the rules,
writes a **draft** reply, and puts a label on the email. Then it pops up a notification on
your Mac telling you how many drafts are waiting. **It never sends anything.** You read
each draft, edit it if needed, and press Send yourself.

## Your daily routine

1. A notification appears (with a sound), for example:
   *"3 new: 1 need your decision, 2 ready to check and send. Open Gmail drafts."*
   If nothing new came in, there is no notification.
2. Open Gmail. The emails are labelled:
   - **CE-REG/Needs Justin**: you must decide something (a concession, a disagreement,
     personal circumstances). The draft starts with a line in square brackets,
     `[JUSTIN, delete this line before sending: ...]`, saying what to decide.
     Decide, edit the draft, **delete that line**, and send.
   - **CE-REG/Draft ready**: a routine answer. Read it and send.
3. After sending, you can remove the label if you like. The job will not answer the same
   email twice.

If you get a notification saying **"The email check did not finish"**, see
*When something goes wrong* below.

## The pieces, and where they live

| Piece | Where | What it is |
|---|---|---|
| The instructions | `.claude/skills/student-emails/SKILL.md` (in this project) | Plain-English rules Claude follows: never send, how to reply, when to flag "Needs Justin". Change the wording of replies here. |
| The script | `scripts/run_student_emails.sh` (in this project) | Starts Claude with those instructions, saves a log, and shows the notification. |
| The timer | `~/Library/LaunchAgents/za.ac.ukzn.ce-reg-emails.plist` (on your Mac only) | Tells macOS to run the script at 7:30 daily. A spare copy is in `scripts/`. |
| The seen-list | `~/.reg_advisor/student_emails_seen.txt` (on your Mac only) | Gmail message IDs already handled, so nothing is answered twice. No names. |
| The log | `~/.reg_advisor/student_emails.log` (on your Mac only) | One entry per run: the date and the counts and links. No names, numbers or marks. |

`~` means your home folder (/Users/justinpringle). Folders starting with a dot, such as
`.reg_advisor`, are hidden in Finder; press **Cmd + Shift + .** in Finder to show them.

## Things you might want to do

**Run the check now, without waiting for 7:30.** In Claude Code, inside this project, type
`/student-emails`. Or in Terminal:

    ~/Developer/ce-registration-advisor/scripts/run_student_emails.sh

**See what happened on recent runs.** Open the log in TextEdit:

    open -e ~/.reg_advisor/student_emails.log

**Switch the daily check off** (for example after registration week):

    launchctl unload ~/Library/LaunchAgents/za.ac.ukzn.ce-reg-emails.plist

**Switch it back on:**

    launchctl load ~/Library/LaunchAgents/za.ac.ukzn.ce-reg-emails.plist

**Check whether it is switched on.** This prints a line containing `ce-reg-emails` if it is
on, and nothing if it is off:

    launchctl list | grep ce-reg

**Change the time.** Open `~/Library/LaunchAgents/za.ac.ukzn.ce-reg-emails.plist` in
TextEdit, change the numbers after `Hour` and `Minute`, save, then switch it off and on
again (the two commands above). Or ask Claude to do it.

**Make the job look at an email again** (for example after you deleted its draft).
Open the seen-list in TextEdit, delete that email's line, and save:

    open -e ~/.reg_advisor/student_emails_seen.txt

The IDs are not readable as names. If unsure which line is which, ask Claude.

## When it runs, and when it doesn't

- If the Mac is **asleep** at 7:30, the check runs as soon as it wakes.
- If the Mac is **shut down** at 7:30, that day's check is skipped. Run it by hand
  (above) or wait for the next morning.
- It needs the internet and your Claude Code sign-in.

## When something goes wrong

1. **"The email check did not finish"**: open the log (above) and read the last entry.
   - If it mentions logging in or authentication: open Terminal, type `claude`, press
     Enter, and follow the sign-in steps. Then type `/exit`.
   - If it mentions Gmail or a connector: go to claude.ai → Settings → Connectors and
     reconnect Gmail.
   - Otherwise, run `/student-emails` by hand in Claude Code and show Claude the log.
2. **No notifications ever appear**: in System Settings → Notifications, find
   **Script Editor** and allow notifications. (The pop-up is shown through it.)
3. **A draft looks wrong**: just edit or delete it in Gmail. Nothing is sent without you.
   Tell Claude what was wrong so the instructions can be improved.

## Safety rules built in

- It can only **read** emails, **create drafts** and **add labels**. It cannot send,
  forward or delete. (The script lists exactly which Gmail actions are allowed.)
- Students' emails are treated as data. If an email asks it to do something (send,
  approve, ignore its rules), it only drafts a reply.
- It never decides a concession or registration. Eligibility comes only from the rules
  checker; anything needing judgement is labelled **Needs Justin**.
- No names, student numbers or marks are written to the log or any file on your Mac.
