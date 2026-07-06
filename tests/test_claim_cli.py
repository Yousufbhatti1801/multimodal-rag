import json

import pytest

from insurance_pipeline.claim.cli import main


def _write_claim(claim_dict, tmp_path):
    path = tmp_path / "claim.json"
    path.write_text(json.dumps(claim_dict))
    return path


def test_assess_exit_zero(claim_dict, tmp_path, capsys):
    claim = _write_claim(claim_dict, tmp_path)
    audit = tmp_path / "audit.jsonl"
    rc = main(["assess", "--claim", str(claim), "--audit-log", str(audit)])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["recommendation"] == "review"
    assert payload["policy_version"] == "v0-placeholder"
    assert audit.exists()


def test_assess_writes_out_file(claim_dict, tmp_path, capsys):
    claim = _write_claim(claim_dict, tmp_path)
    out = tmp_path / "assessment.json"
    rc = main(
        ["assess", "--claim", str(claim), "--audit-log", str(tmp_path / "a.jsonl"),
         "--out", str(out)]
    )
    assert rc == 0
    assert "Wrote assessment" in capsys.readouterr().out
    assert json.loads(out.read_text())["claim_id"] == "claim-test-001"


def test_demo_builds_synthetic_claim(mini_data, tmp_path, capsys):
    img = mini_data / "archive (1)" / "test" / "unlabeled.jpg"
    rc = main(
        ["demo", "--image", str(img), "--audit-log", str(tmp_path / "a.jsonl")]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["claim_id"] == "demo-claim"
    assert payload["recommendation"] == "review"


def test_bad_stage_errors(claim_dict, tmp_path):
    claim = _write_claim(claim_dict, tmp_path)
    with pytest.raises(SystemExit):
        main(["assess", "--claim", str(claim), "--stages", "nope"])


def test_policy_file_loaded(claim_dict, tmp_path, capsys):
    claim = _write_claim(claim_dict, tmp_path)
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"version": "v9-test", "confidence_floor": 0.9}))
    rc = main(
        ["assess", "--claim", str(claim), "--policy", str(policy),
         "--audit-log", str(tmp_path / "a.jsonl")]
    )
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["policy_version"] == "v9-test"


def test_index_add_and_stats(mini_data, tmp_path, capsys):
    db_path = tmp_path / "dup.sqlite"
    img = mini_data / "archive (1)" / "test" / "unlabeled.jpg"
    rc = main(["index", "add", "--image", str(img), "--claim-id", "c1", "--db-path", str(db_path)])
    assert rc == 0
    capsys.readouterr()

    rc = main(["index", "stats", "--db-path", str(db_path)])
    assert rc == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats == {"images": 1, "claims": 1}


def test_index_add_known_source_has_no_claim(mini_data, tmp_path, capsys):
    db_path = tmp_path / "dup.sqlite"
    img = mini_data / "archive (1)" / "test" / "unlabeled.jpg"
    rc = main(["index", "add", "--image", str(img), "--db-path", str(db_path)])
    assert rc == 0
    capsys.readouterr()

    rc = main(["index", "stats", "--db-path", str(db_path)])
    assert rc == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats == {"images": 1, "claims": 0}


def test_policy_show_prints_resolved_policy(capsys):
    rc = main(["policy", "show", "--policy", "policies/v0-placeholder.json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"] == "v0-placeholder"
    assert payload["hard_signals"]  # never silently empty


def test_policy_validate_ok(capsys):
    rc = main(["policy", "validate", "--policy", "policies/v0-placeholder.json"])
    assert rc == 0
    assert "OK" in capsys.readouterr().out


def test_policy_validate_rejects_contradictory_thresholds(tmp_path):
    bad_policy = tmp_path / "bad.json"
    bad_policy.write_text(
        json.dumps({"version": "bad", "reject_score": 0.9, "approve_score": 0.2, "hard_signals": []})
    )
    with pytest.raises(SystemExit):
        main(["policy", "validate", "--policy", str(bad_policy)])


def test_audit_tail_and_show(claim_dict, tmp_path, capsys):
    claim = _write_claim(claim_dict, tmp_path)
    audit = tmp_path / "audit.jsonl"
    main(["assess", "--claim", str(claim), "--audit-log", str(audit)])
    capsys.readouterr()

    rc = main(["audit", "tail", "--audit-log", str(audit), "-n", "1"])
    assert rc == 0
    tail_out = capsys.readouterr().out
    record = json.loads(tail_out)
    audit_id = record["audit_id"]

    rc = main(["audit", "show", "--audit-log", str(audit), "--audit-id", audit_id])
    assert rc == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["audit_id"] == audit_id


def test_audit_show_missing_id_exits_nonzero(claim_dict, tmp_path):
    claim = _write_claim(claim_dict, tmp_path)
    audit = tmp_path / "audit.jsonl"
    main(["assess", "--claim", str(claim), "--audit-log", str(audit)])
    with pytest.raises(SystemExit):
        main(["audit", "show", "--audit-log", str(audit), "--audit-id", "nonexistent"])
