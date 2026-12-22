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


# The direction marks LRM, RLM and ALM (U+200E, U+200F, U+061C) print as
# nothing but can move the punctuation and digits next to them, as in a path
# or a pasted name. Arabic and Hebrew text uses them, so the reports keep
# them and only vfc's messages show them. The zero-width joiners U+200C and
# U+200D are kept everywhere: Persian, Indic scripts and emoji need them,
# and they do not reorder text.
_MARKS = re.compile("[\u061c\u200e\u200f]")


def show_message(text: str) -> str:
    """As show_controls, with the direction marks shown too, for a message."""
    return show_controls(_MARKS.sub(lambda m: f"[U+{ord(m.group(0)):04X}]", text))


# Tabs and line breaks, which show_controls keeps. U+2028 and U+2029 end a
# line for str.splitlines, editors and log viewers, though most terminals
# print them as nothing at all.
_LINE_BREAKS = re.compile("[\t\n\r\u2028\u2029]")


def show_one_line(text: str) -> str:
    """Text typed by the user, such as a --model name, for a one-line message.

    show_controls keeps tabs and line breaks, which belong in transcripts and
    reports. Here they are shown as [U+XXXX] too, so the text cannot spill
    onto a line that passes for a message of its own.
    """
    return show_message(_LINE_BREAKS.sub(lambda m: f"[U+{ord(m.group(0)):04X}]", text))


def show_path(path: object) -> str:
    """A file or folder path for a one-line message.

    As show_one_line: "file not found:" for a file named "talk", a line
    break and "fake.wav" stays on one line.
    """
    return show_one_line(str(path))
