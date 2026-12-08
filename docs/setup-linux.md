# Setup on Linux

This is the setup Jarvis-Linux must run first, on the home Linux
machine. It takes about 10 minutes, plus the Chromium download.

## 1. Requirements

- Linux, Python 3.10 or newer, Node is not required.
- About 500 MB free for Chromium and the Python packages.
- A user account that can install packages. No root password is
  needed for the Python install, but system libraries for Chromium
  may need sudo.

## 2. Clone the repo

```bash
git clone https://github.com/madhavmadupu/browser-agent-kit.git
cd browser-agent-kit
```

## 3. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

## 4. Install Chromium for Playwright

```bash
python -m playwright install chromium
```

If Playwright asks for system libraries, run the command it prints,
usually:

```bash
sudo python -m playwright install-deps chromium
```

## 5. Run the smoke tests

No live browser or login is needed for these tests.

```bash
python -m pytest -q
```

Expected: all tests pass. If a test fails, stop and read the error,
do not continue to a live site.

## 6. Check the CLI works

```bash
python -m browser_agent_kit.cli --help
python -m browser_agent_kit.cli check https://example.com
```

The check command opens Chromium, loads example.com, prints its
title and text, and saves a screenshot to `shots/`. The first run
creates the profile at `~/.browser-agent-kit/profile`.

## 7. Sign in once, by hand

Pick a site you need, for example Google, and run:

```bash
python -m browser_agent_kit.cli signin https://accounts.google.com
```

A browser window opens. Sign in by hand in that window, with the
account you choose there. Do not type your password into the
terminal or into chat. When the page leaves the sign-in screen, the
agent continues and the session is saved in your profile.

Repeat this for each site that needs a login, for example Luma,
Kaggle, or Devpost. Each sign-in is saved in the same profile.

## 8. Run an example task

```bash
python -m browser_agent_kit.cli run examples/check_page.json
python -m browser_agent_kit.cli run examples/read_dashboard.json
```

Edit the task files to change the URL or selectors. Keep a copy of
any task you change, so you can review it before it runs.

## 9. Use it from an agent

An agent should call the CLI, not import the browser directly, so
every run is logged as a task file. Example, from a shell:

```bash
python -m browser_agent_kit.cli run examples/register_event.json
```

The agent reads the JSON output, checks the title and text, and
reports back. If a step fails, the agent stops, reads the error,
and asks the user before retrying.

## Troubleshooting

- `Playwright is not installed`: run `pip install -r requirements.txt`
  inside the virtual environment, and check you activated it.
- `Executable does not exist`: run `python -m playwright install chromium`.
- `Permission denied` on the profile: check who owns
  `~/.browser-agent-kit/profile`, and do not run the agent as root
  after running it as a normal user, or the reverse.
- A site shows a bot check or 403: the profile may be new. Sign in
  by hand once, in a visible window, not headless, and try again.
  If it still fails, the site may block automation, and a human
  must do that step.
- `net::ERR_TUNNEL_CONNECTION_FAILED` in a sandboxed VM: the VM
  proxy blocks direct Chromium traffic. This is a network limit of
  that VM, not a code bug. Run the same command on the home Linux
  machine, where Chromium has direct network access.
- `TimeoutError` on sign-in: the 120 second default ran out. Sign
  in faster, or pass `--timeout-seconds 300` to the signin command.
- Two agents running at once: do not run two browser tasks on the
  same profile at the same time. Playwright locks the profile.
  Run one task, finish it, then run the next.
