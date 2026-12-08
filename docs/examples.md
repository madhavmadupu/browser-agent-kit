# Examples

## Check a page

```bash
python -m browser_agent_kit.cli check https://example.com
```

Or run the task file:

```bash
python -m browser_agent_kit.cli run examples/check_page.json
```

This opens the page, prints its title and text, lists its links,
and saves a screenshot to `shots/example.png`.

## Sign in with Google

```bash
python -m browser_agent_kit.cli run examples/sign_in_google.json
```

This opens accounts.google.com and waits up to 180 seconds for
you to sign in by hand in the browser window. It never asks for
your password. When the page leaves the sign-in screen, it prints
the page text. Your session is saved in your profile, so the next
Google task does not need a fresh sign-in.

## Register for an event

Edit `examples/register_event.json` first, and change the event
URL to the event you want. The example uses a Luma event page.

```bash
python -m browser_agent_kit.cli run examples/register_event.json
```

Steps in that file: open Luma, wait for manual sign-in, open the
event page, read it, click Register, wait, read the confirmation,
and save a screenshot. If the event asks for a fee, stop. The
agent does not pay. If a field needs a choice the task does not
give, stop and ask the user.

## Read a dashboard

Edit `examples/read_dashboard.json` first, and change the URL to
your dashboard, for example a Hack2skill dashboard.

```bash
python -m browser_agent_kit.cli run examples/read_dashboard.json
```

Steps: open the dashboard, wait for manual sign-in if needed,
read the page, list its links, and save a screenshot.

## Write your own task

A task is a JSON file with a name, an optional start URL, and a
list of steps. Example:

```json
{
  "name": "my-task",
  "start_url": "https://example.com",
  "steps": [
    {"action": "navigate", "url": "https://example.com"},
    {"action": "read"},
    {"action": "screenshot", "path": "shots/my-task.png"}
  ]
}
```

Supported actions: navigate, read, click, fill, wait, screenshot,
press, scroll, signin_wait, get_text, get_links, evaluate.

- `click` needs a `selector`, for example `text=Register` or
  `#submit-button`.
- `fill` needs a `selector` and a `value`. It refuses password
  fields.
- `press` needs a `key`, for example `Enter`.
- `wait` takes `seconds`, default 2.
- `signin_wait` takes `timeout_seconds`, default 120.
- `get_text` needs a `selector`.
- `evaluate` needs a `script`, a JavaScript expression.

Validate a task before you run it, by running the smoke tests or
by loading it with the task validator. A task with an unknown
action or a missing field fails before the browser opens.
