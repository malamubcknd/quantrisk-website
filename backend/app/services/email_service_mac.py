"""
macOS email sender (Microsoft Outlook for Mac, classic interface).

Kept separate from email_service.py so the Windows (pywin32) logic is untouched.
email_service.send_email() calls this only when running on macOS.
"""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile

logger = logging.getLogger(__name__)

_SCRIPT = '''
on run argv
    set theSubject to item 1 of argv
    set htmlPath to item 2 of argv
    set toList to paragraphs of (item 3 of argv)
    set ccList to paragraphs of (item 4 of argv)
    set theHtml to read (POSIX file htmlPath) as «class utf8»
    tell application "Microsoft Outlook"
        set m to make new outgoing message with properties {subject:theSubject, content:theHtml}
        repeat with a in toList
            if (a as text) is not "" then make new to recipient at m with properties {email address:{address:(a as text)}}
        end repeat
        repeat with a in ccList
            if (a as text) is not "" then make new cc recipient at m with properties {email address:{address:(a as text)}}
        end repeat
        send m
    end tell
end run
'''


def send_via_outlook_mac(subject: str, html_body: str, to: list[str], cc: list[str], verbose: bool = False) -> bool:
    """Send an HTML email through the Outlook desktop app on a Mac. Returns True on success."""
    html_path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
            f.write(html_body)
            html_path = f.name
        res = subprocess.run(
            ["osascript", "-e", _SCRIPT, subject, html_path, "\n".join(to), "\n".join(cc)],
            capture_output=True, text=True, timeout=90,
        )
        if res.returncode != 0:
            logger.error(
                f"Failed to send '{subject}' via Outlook for Mac: {res.stderr.strip() or 'unknown error'}. "
                "Check: Outlook desktop app is installed, open and signed in, 'New Outlook' toggle is OFF, "
                "and Terminal is allowed to control Outlook (System Settings > Privacy & Security > Automation)."
            )
            return False
        if verbose:
            logger.info(f"[SENT via Outlook for Mac] {subject} -> {', '.join(to)}")
        return True
    except Exception as e:
        logger.error(f"Failed to send '{subject}' via Outlook for Mac: {e}")
        return False
    finally:
        if html_path:
            try:
                os.unlink(html_path)
            except OSError:
                pass