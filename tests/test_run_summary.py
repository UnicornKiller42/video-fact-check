from vfc import cli


def _claims(*verdicts):
    return [{"text": f"claim {i}", "verdict": v} for i, v in enumerate(verdicts)]


def _run_cli(monkeypatch, tmp_path, report, *extra):
    monkeypatch.setattr(cli, "run", lambda *args, **kwargs: report)
    out = tmp_path / "out"
    cli.main(["clip.mp4", "-o", str(out), "--cache", str(tmp_path / "c"), *extra])
    return out


def test_finished_run_prints_verdict_counts_and_report_path(monkeypatch, tmp_path, capsys):
    report = {
        "input": "clip.mp4",
        "claims": _claims("supported", "unverifiable", "contradicted", "unverifiable"),
    }
    out = _run_cli(monkeypatch, tmp_path, report)
    printed = capsys.readouterr().out
    assert (
        "Checked 4 claims: 1 supported, 1 contradicted, 0 misleading, 2 unverifiable."
        in printed
    )
    assert str(out / "report.html") in printed


def test_one_claim_and_unknown_label(monkeypatch, tmp_path, capsys):
    _run_cli(monkeypatch, tmp_path, {"input": "clip.mp4", "claims": _claims("maybe")})
    assert (
        "Checked 1 claim: 0 supported, 0 contradicted, 0 misleading, 1 unverifiable."
        in capsys.readouterr().out
    )


def test_run_without_claims_says_so(monkeypatch, tmp_path, capsys):
    _run_cli(monkeypatch, tmp_path, {"input": "clip.mp4", "claims": []})
    assert "No checkable claims found." in capsys.readouterr().out


def test_dry_run_prints_no_summary(monkeypatch, tmp_path, capsys):
    _run_cli(monkeypatch, tmp_path, {"dry_run": True, "estimates": {}}, "--dry-run")
    printed = capsys.readouterr().out
    assert "Checked" not in printed
    assert "Report:" not in printed
