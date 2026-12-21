from vfc import cli


def test_report_path_shows_hidden_controls(monkeypatch, tmp_path, capsys):
    # A folder named with an escape code or a bidi override must not
    # recolour the terminal or disguise the name in the "Report:" line.
    monkeypatch.setattr(cli, "run", lambda *a, **k: {"input": "clip.mp4", "claims": []})
    out = tmp_path / "rep\x1b[31mort‮"
    cli.main(["clip.mp4", "-o", str(out), "--cache", str(tmp_path / "c")])
    printed = capsys.readouterr().out
    assert "\x1b" not in printed
    assert "‮" not in printed
    assert "rep[U+001B][31mort[U+202E]" in printed
