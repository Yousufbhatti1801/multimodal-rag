from insurance_pipeline.claim import AuditLog, read_audit
from insurance_pipeline.claim.audit import new_audit_id


def test_audit_appends_never_truncates(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    id1 = log.append(new_audit_id(), "c1", "v0", "ok", {"prechecks": []})
    id2 = log.append(new_audit_id(), "c2", "v0", "stage_failed", {}, errors=["detection: x"])
    records = list(read_audit(log.path))
    assert [r["audit_id"] for r in records] == [id1, id2]
    assert records[1]["errors"] == ["detection: x"]
    assert all(r["timestamp"] for r in records)


def test_audit_creates_parent_dirs(tmp_path):
    log = AuditLog(tmp_path / "nested" / "dir" / "audit.jsonl")
    log.append(new_audit_id(), "c1", "v0", "ok", {})
    assert len(list(read_audit(log.path))) == 1
