"""Show hidden control characters as visible text."""

from __future__ import annotations

import re

# Bidi overrides and isolates (U+202A-202E, U+2066-2069) reorder the text
# around them: "invoice" + U+202E + "fdp.exe" shows as "invoiceexe.pdf".
# C0 and C1 controls other than tab and line breaks, and DEL, can move the
# cursor or recolour a terminal. Each is shown as "[U+XXXX]" instead.
_HIDDEN = re.compile("[‪-‮⁦-⁩\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def show_controls(text: str) -> str:
    """The text with each bidi control and terminal control shown as [U+XXXX]."""
    return _HIDDEN.sub(lambda m: f"[U+{ord(m.group(0)):04X}]", text)
