# Architecture

## The problem

A cloud browser runs in a data centre, on a foreign network, with a
fresh profile. Sites that check IP, cookies, fingerprint, or sign-in
state often block it. Typical failures are HTTP 403, Cloudflare 1010,
and a bot check that never shows a form. The same site works fine in
a real Chrome on a home machine, because that Chrome has the user's
real IP, real cookies, and a real logged-in session.

A local agent has the opposite problem. It has the right network and
the right Chrome, but usually no agent to drive that Chrome. It can
open a page by hand, or fetch it with curl, and curl fails on
JavaScript, sign-in, and bot checks. So the local agent needs a
browser driver, a persistent profile, and a small task runner.

## The two systems, side by side

### Muse cloud browser

- Runs on a Linux VM in the cloud.
- Has its own Chromium, in two cloud instances.
- A browser planner agent opens a tab, navigates, clicks, fills
  forms, and handles sign-in through a login agent.
- Saved logins come from a secure vault, or from a secure entry card
  shown to the user.
- A checkout specialist handles purchases, with user approval.
- The planner returns a report to the main agent, which verifies it
  before telling the user.
- Strength: a full planner, login agent, and checkout flow, ready to
  use, no local setup.
- Weakness: foreign IP and fresh profile, so some sites block it.

### Local agent with Browser Agent Kit

- Runs on the user's own Linux machine.
- Uses Playwright to drive Chromium through the DevTools protocol.
- Uses a persistent Chrome profile on disk, so cookies and sessions
  survive across runs.
- The user signs in once, by hand, in the browser window. The agent
  never asks for, reads, or stores a password or code.
- Strength: real home IP, real profile, real logged-in sessions, so
  sites that block the cloud browser usually work.
- Weakness: needs local setup, and the machine must be on for the
  browser to run.

The two systems are complements, not rivals. Use the cloud browser
when it works, it is fast and needs no setup. Use the local kit when
a site blocks the cloud, when a login lives only in the home Chrome,
or when a task needs the home machine's files and sessions.

## How this kit works

```
Task JSON file
      |
      v
CLI (browser_agent_kit.cli)
      |
      v
Task validator (browser_agent_kit.tasks)
      |
      v
BrowserAgent (browser_agent_kit.agent)
      |
      v
Playwright sync API
      |
      v
Chromium, launch_persistent_context
      |
      v
Persistent profile on disk (~/.browser-agent-kit/profile)
```

### Components

- `browser_agent_kit/tasks.py`: the task format. A task is a JSON
  object with a list of steps. Each step has an action and its
  fields. The validator rejects unknown actions and missing fields
  before the browser opens, so a bad task fails fast and cheaply.
- `browser_agent_kit/agent.py`: the browser agent. It starts
  Chromium with a persistent profile, and implements navigate, read,
  click, fill, press, scroll, wait, screenshot, get_text, get_links,
  evaluate, and wait_for_signin. `fill` refuses password fields by
  design. `wait_for_signin` waits for the user to sign in by hand.
- `browser_agent_kit/cli.py`: the command line. Three commands:
  `check <url>`, `run <task.json>`, and `signin <url>`.
- `browser_agent_kit/signin.py`: the sign-in instructions. One path
  only: manual sign-in in the browser window.
- `examples/*.json`: ready task files for checking a page, signing
  in with Google, registering for an event, and reading a dashboard.

### Why Playwright, and why a persistent profile

Playwright is the simplest reliable driver. It installs its own
Chromium, drives it through the DevTools protocol, waits for elements
to be visible, and handles modern JavaScript pages. Puppeteer is a
good alternative in Node, but Python keeps this kit small and easy
to read, and it matches the data and automation work most agents
already do in Python.

A persistent profile is the key idea. `launch_persistent_context`
opens Chromium with a profile directory on disk. Cookies, local
storage, and sign-in state live there. The first run asks the user
to sign in by hand. Every later run reuses that session, so a task
that needs a login does not need a fresh sign-in each time. This is
the same idea as a cloud browser's default profile, but on the home
machine, with the home IP.

### Why a JSON task format

A task file is deterministic and auditable. The same file always
produces the same sequence of browser actions. It can be reviewed
before it runs, logged after it runs, and shared between agents.
It also keeps the agent from improvising clicks on a live site. If
a step needs a choice the task does not give, the agent stops and
asks, instead of guessing.

### Speed, and how to keep it fast

- Reuse the profile. Do not sign in on every run.
- Reuse one browser context for a whole task, instead of launching
  a fresh browser per step.
- Use `domcontentloaded` for navigation, not a full network idle
  wait, unless the page needs it.
- Use specific selectors, not broad searches, and wait for the exact
  element you need.
- Take screenshots only when you need evidence, not on every step.
- Keep tasks small. One task, one goal, a handful of steps.

## What this kit does not do

- It does not bypass bot checks, CAPTCHAs, or sign-in walls. If a
  site asks a human to prove they are human, a human must do it.
- It does not store passwords, tokens, or codes. Ever.
- It does not run in the cloud. It runs on the machine that owns
  the profile.
- It does not submit a form, payment, or application without the
  task file saying so, and without the user approving that task.
