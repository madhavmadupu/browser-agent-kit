# Security

## Rules

1. No password, one-time code, token, cookie, or API key is ever
   written to a file, log, chat message, task file, or commit by
   this kit. Sign-in is manual, in the browser window, by the user.
2. The profile directory holds cookies and session state. It is in
   `.gitignore` and must never be committed, copied, shared, or
   uploaded. Treat it like a password.
3. Do not share screenshots that show a signed-in account, a code,
   or personal data, unless the user asks for that exact screenshot.
4. Do not run two agents on the same profile at the same time.
5. Do not bypass a bot check, CAPTCHA, or sign-in wall. If a site
   asks a human to prove they are human, a human must do it.
6. Do not submit a form, payment, application, or registration
   without the task file saying so, and without the user approving
   that task first.
7. Review a task file before you run it. A task file is code that
   clicks on a live site. If you did not write it, read it first.

## What the agent can and cannot do

The agent can open pages, read text, click, fill non-password
fields, wait, and take screenshots, all from a task file the user
approved. It cannot read a password, recover a code, or use a
session it does not own. The `fill` method refuses password fields
on purpose, so a task cannot be tricked into typing a password.

## Profile safety

- The default profile is `~/.browser-agent-kit/profile`.
- Keep that directory on the home machine only. Do not sync it to
  cloud storage, do not back it up to a shared drive, and do not
  copy it to another machine.
- If you think a profile is compromised, delete the profile
  directory, sign in again by hand, and change the passwords for
  the accounts that were signed in there.
- Use a separate profile per user or per purpose, if more than one
  person uses the same machine. Pass `--profile` to the CLI to
  choose a different profile directory.

## Reporting a security issue

If you find a security problem in this kit, open a GitHub issue in
this repo with the details, but do not include a password, token,
code, cookie, or screenshot of a signed-in session. If the issue
involves a live account, change that account's password first.
