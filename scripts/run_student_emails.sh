#!/bin/zsh
# Daily: draft replies to "CE-REG 2027" student emails in Justin's Gmail.
# Switch on:  cp scripts/za.ac.ukzn.ce-reg-emails.plist ~/Library/LaunchAgents/ && launchctl load ~/Library/LaunchAgents/za.ac.ukzn.ce-reg-emails.plist
# Switch off: launchctl unload ~/Library/LaunchAgents/za.ac.ukzn.ce-reg-emails.plist && rm ~/Library/LaunchAgents/za.ac.ukzn.ce-reg-emails.plist
# Only drafts and labels; it cannot send. The log holds counts and links only.
export PATH="/Users/justinpringle/.nvm/versions/node/v24.14.1/bin:/usr/bin:/bin:/usr/sbin:/sbin"   # launchd starts with almost no PATH
cd "${0:A:h}/.." || exit 1
mkdir -p ~/.reg_advisor
{
  print "== $(date '+%Y-%m-%d %H:%M')"
  ~/.local/bin/claude -p "/student-emails" --allowedTools \
    "mcp__claude_ai_Gmail__list_labels" "mcp__claude_ai_Gmail__create_label" \
    "mcp__claude_ai_Gmail__search_threads" "mcp__claude_ai_Gmail__get_thread" \
    "mcp__claude_ai_Gmail__create_draft" "mcp__claude_ai_Gmail__label_thread" \
    "Bash(node scripts/check_plan.js:*)" "Bash(mkdir -p ~/.reg_advisor)" \
    "Read" "Edit(~/.reg_advisor/student_emails_seen.txt)"
} >> ~/.reg_advisor/student_emails.log 2>&1
