import json
from pathlib import Path

from clearance_scorer.cli import main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_cli_scores_examples_offline(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    out = tmp_path / "results.json"
    assert main(["score", str(EXAMPLES / "listings.json"), "--out", str(out)]) == 0

    stdout = capsys.readouterr().out
    assert "offline fallback" in stdout and "VERDICT" in stdout
    data = json.loads(out.read_text())
    assert data["as_of"] == "2026-12-01"
    assert [r["verdict"] for r in data["results"]] == ["BUY", "WATCH", "WATCH", "PASS", "PASS"]


def test_cli_config_override_changes_thresholds(tmp_path, monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    out = tmp_path / "results.json"
    args = ["score", str(EXAMPLES / "listings.json"), "--out", str(out)]
    main([*args, "--config", str(EXAMPLES / "config.example.json")])
    verdicts = [r["verdict"] for r in json.loads(out.read_text())["results"]]
    assert verdicts[2] == "PASS"  # 6.5% margin is below the stricter 8% watch threshold
