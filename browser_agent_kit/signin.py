"""Sign-in flow for Browser Agent Kit.

There is only one sign-in path in this kit: the user signs in by hand
in the browser window. This module is the human-facing explanation of
that flow, and the helper the CLI calls.

Never put a password, one-time code, token, or cookie into a task file,
a log, a chat message, or this codebase. If a site offers Google
sign-in, use that in the browser window, with the account the user
chooses there.
"""

from __future__ import annotations


def signin_instructions(url: str) -> str:
    """Return the sign-in instructions shown before a manual sign-in."""
    return (
        f"Opening {url} in your Chrome profile.\n"
        "1. Sign in by hand in the browser window.\n"
        "2. Use Google sign-in if the site offers it.\n"
        "3. Do not type your password or code into this terminal or chat.\n"
        "4. When the page leaves the sign-in screen, this agent continues.\n"
        "Your session is saved in your local profile only."
    )
