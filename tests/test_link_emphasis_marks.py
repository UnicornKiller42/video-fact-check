"""Emphasis marks around a bare link stay out of the link in report.md.

GitHub's own autolinks leave a closing "_" or "~" out, but vfc took them in,
so "~~https://example.org/a~~" linked "https://example.org/a~~".
"""

import pytest

from vfc.report import _md_escape


@pytest.mark.parametrize(
    "text, expected",
    [
        ("_https://example.org/a_", r"\_<https://example.org/a>\_"),
        ("__https://example.org/a__.", r"\_\_<https://example.org/a>\_\_."),
        ("~~https://example.org/a~~", r"\~\~<https://example.org/a>\~\~"),
        ("_www.example.org_", r"\_<https://www.example.org>\_"),
    ],
)
def test_closing_emphasis_is_not_part_of_the_link(text, expected):
    assert _md_escape(text) == expected


def test_marks_inside_a_link_are_kept():
    assert _md_escape("https://example.org/~user/a_b") == "<https://example.org/~user/a_b>"
    assert _md_escape("https://en.wikipedia.org/wiki/A_(b)") == (
        "<https://en.wikipedia.org/wiki/A_(b)>"
    )
