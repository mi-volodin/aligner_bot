"""Tests for phrase templates and formatting."""

from aligner_bot.phrases import DEFAULT_PHRASES, FALLBACK_PHRASE, format_phrase


def test_all_two_user_phrases_format_cleanly() -> None:
    assert len(DEFAULT_PHRASES[2]) > 0
    for template in DEFAULT_PHRASES[2]:
        rendered = format_phrase(template, "@alice", "@bob")
        assert "@alice" in rendered
        assert "@bob" in rendered


def test_all_one_user_phrases_format_cleanly() -> None:
    assert len(DEFAULT_PHRASES[1]) > 0
    for template in DEFAULT_PHRASES[1]:
        rendered = format_phrase(template, "@alice")
        assert "@alice" in rendered


def test_format_phrase_fallback_when_none() -> None:
    assert format_phrase(None, "@alice") == FALLBACK_PHRASE
