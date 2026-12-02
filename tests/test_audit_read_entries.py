import json

import pytest

from src.core.audit_writer import AuditWriter


def _write_logs(audit_dir, days=3, per_day=50):
    logs = audit_dir / "logs"
    logs.mkdir(parents=True)
    for d in range(days):
        date = f"2026-11-{20 + d:02d}"
        with open(logs / f"audit-{date}.jsonl", "w") as f:
            for i in range(per_day):
                f.write(
                    json.dumps(
                        {
                            "id": f"{date}-{i}",
                            "event_type": "violation" if i % 7 == 0 else "task_start",
                            "user_id": f"user-{i % 5}",
                            "session_id": f"s-{i % 3}",
                        }
                    )
                    + "\n"
                )
            f.write("\nnot json\n")


def _read_all(writer, **filters):
    return writer.read_entries(limit=10**9, **filters)


@pytest.mark.parametrize(
    "filters",
    [
        {},
        {"event_type": "violation"},
        {"user_id": "user-2"},
        {"session_id": "s-1", "event_type": "task_start"},
        {"user_id": "nobody"},
        {"date": "2026-11-21"},
    ],
)
@pytest.mark.parametrize("limit,offset", [(1, 0), (10, 0), (50, 0), (60, 45), (100, 0), (7, 140), (5, 1000)])
def test_paged_read_matches_full_scan(tmp_path, filters, limit, offset):
    _write_logs(tmp_path)
    writer = AuditWriter(audit_dir=str(tmp_path))
    expected = _read_all(writer, **filters)[offset : offset + limit]
    assert writer.read_entries(limit=limit, offset=offset, **filters) == expected


def test_newest_file_first_and_file_order_kept(tmp_path):
    _write_logs(tmp_path)
    writer = AuditWriter(audit_dir=str(tmp_path))
    ids = [e["id"] for e in writer.read_entries(limit=52)]
    assert ids[:50] == [f"2026-11-22-{i}" for i in range(50)]
    assert ids[50:] == ["2026-11-21-0", "2026-11-21-1"]


@pytest.mark.parametrize("limit,offset", [(10, -5), (-3, 0), (5, -200), (-10, 20)])
def test_negative_bounds_match_full_scan(tmp_path, limit, offset):
    _write_logs(tmp_path)
    writer = AuditWriter(audit_dir=str(tmp_path))
    expected = _read_all(writer)[offset : offset + limit]
    assert writer.read_entries(limit=limit, offset=offset) == expected


def test_older_logs_not_opened_once_page_filled(tmp_path, monkeypatch):
    import builtins

    import src.core.audit_writer as audit_writer

    _write_logs(tmp_path)
    writer = AuditWriter(audit_dir=str(tmp_path))
    opened = []

    def tracking_open(path, *args, **kwargs):
        opened.append(str(path))
        return builtins.open(path, *args, **kwargs)

    monkeypatch.setattr(audit_writer, "open", tracking_open, raising=False)
    writer.read_entries(limit=10)
    assert [p for p in opened if p.endswith(".jsonl")] == [str(tmp_path / "logs" / "audit-2026-11-22.jsonl")]
