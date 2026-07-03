from insurance_pipeline.ingestion.cli import main


def test_stats_exit_zero(mini_data, capsys):
    rc = main(["--data-root", str(mini_data), "stats"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Total unified samples: 14" in out
    assert "Total detections:      8" in out


def test_peek_exit_zero(mini_data, capsys):
    rc = main(["--data-root", str(mini_data), "peek", "--n", "2"])
    assert rc == 0
    out = capsys.readouterr().out
    assert out.count('"sample_id"') == 2


def test_manifest_exit_zero(mini_data, tmp_path, capsys):
    out_file = tmp_path / "m.jsonl"
    rc = main(["--data-root", str(mini_data), "manifest", "--out", str(out_file)])
    assert rc == 0
    assert "Wrote 14 records" in capsys.readouterr().out
    assert out_file.exists()


def test_sources_filter_cli(mini_data, capsys):
    rc = main(["--data-root", str(mini_data), "--sources", "severity_folder", "stats"])
    assert rc == 0
    assert "Total unified samples: 6" in capsys.readouterr().out


def test_bad_source_errors(mini_data):
    import pytest

    with pytest.raises(SystemExit):
        main(["--data-root", str(mini_data), "--sources", "nope", "stats"])
