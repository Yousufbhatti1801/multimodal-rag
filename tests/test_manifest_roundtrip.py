from insurance_pipeline.ingestion import (
    load_all,
    read_manifest,
    write_manifest,
)


def test_manifest_roundtrip(mini_data, tmp_path):
    out = tmp_path / "manifest.jsonl"
    n = write_manifest(out, data_root=mini_data)
    assert n == 14
    assert sum(1 for _ in out.open()) == 14

    original = list(load_all(mini_data))
    restored = list(read_manifest(out))
    assert len(restored) == len(original)
    # round-trip is lossless
    assert [s.to_dict() for s in restored] == [s.to_dict() for s in original]


def test_manifest_read_sizes(mini_data, tmp_path):
    out = tmp_path / "manifest.jsonl"
    write_manifest(out, data_root=mini_data, sources=["severity_folder"], read_sizes=True)
    restored = list(read_manifest(out))
    # stub PNGs are 1x1; with read_sizes we should get real ints, not None
    assert all(s.width == 1 and s.height == 1 for s in restored)
