# Browser Agent Kit

Give a local agent the ability to use a browser efficiently and fast,
like a cloud browser, but from a home machine with a real Chrome
profile.

Built by Madhav Madupu, for Jarvis-Linux and any local agent that
needs to browse, sign in, register, and read dashboards without
fighting bot checks every time.

## Why this exists

A cloud browser runs in a data centre, on a foreign network, with a
fresh profile. Sites that check IP, cookies, or fingerprint often
block it with HTTP 403, Cloudflare 1010, or a bot check that never
shows a form. The same site works fine in a real Chrome on a home
machine, because that Chrome has the user's real IP, real cookies,
and a real logged-in session.

A local agent has the opposite problem. It has the right network
and the right Chrome, but usually no agent to drive that Chrome.
This kit fixes that, with Playwright, a persistent profile, and a
small JSON task runner.

## Quick start, on Linux

```bash
git clone https://github.com/madhavmadupu/browser-agent-kit.git
cd browser-agent-kit
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python -m pytest -q
python -m browser_agent_kit.cli check https://example.com
```

Full setup, with troubleshooting, is in [docs/setup-linux.md](docs/setup-linux.md).

## Usage

Check a page:

```bash
python -m browser_agent_kit.cli check https://example.com
```

Run a task file:

```bash
python -m browser_agent_kit.cli run examples/check_page.json
python -m browser_agent_kit.cli run examples/register_event.json
```

Sign in once, by hand:

```bash
python -m browser_agent_kit.cli signin https://accounts.google.com
```

A browser window opens. Sign in by hand in that window. The agent
never asks for your password or code, and the session is saved in
your profile for the next run.

## How it works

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
Playwright, Chromium, persistent profile
```

- A task is a JSON file with a list of steps. The same file always
  produces the same browser actions, so it can be reviewed, logged,
  and shared between agents.
- The agent starts Chromium with a persistent profile on disk, so
  cookies and sign-in state survive across runs.
- The agent implements navigate, read, click, fill, press, scroll,
  wait, screenshot, get_text, get_links, evaluate, and
  wait_for_signin. `fill` refuses password fields by design.

Full architecture, with a comparison of cloud browsers and local
agents, is in [docs/architecture.md](docs/architecture.md).

## Examples

- `examples/check_page.json`: open a page, read it, list links,
  save a screenshot.
- `examples/sign_in_google.json`: open Google sign-in and wait for
  manual sign-in.
- `examples/register_event.json`: sign in, open an event page,
  click Register, read the confirmation.
- `examples/read_dashboard.json`: open a dashboard, read it, save
  a screenshot.

More detail, and how to write your own task, is in
[docs/examples.md](docs/examples.md).

## Security

- No password, code, token, or cookie is ever written to a file,
  log, chat, or commit by this kit. Sign-in is manual, in the
  browser window.
- The profile directory holds cookies and session state. It is in
  `.gitignore` and must never be committed, copied, or shared.
- Do not bypass a bot check or CAPTCHA. If a site asks a human to
  prove they are human, a human must do it.
- Review a task file before you run it.

Full rules are in [docs/security.md](docs/security.md).

## Tests

```bash
python -m pytest -q
```

Smoke tests need no live browser and no login. They check the task
format, the CLI, and the sign-in instructions.

Linting, with ruff if installed:

```bash
ruff check browser_agent_kit tests
ruff format --check browser_agent_kit tests
```

## Project layout

```
browser_agent_kit/   Python agent, CLI, task format, sign-in flow
docs/                architecture, setup-linux, security, examples
examples/            ready JSON task files
tests/               smoke tests, no live login needed
```

## License

MIT. See [LICENSE](LICENSE).
