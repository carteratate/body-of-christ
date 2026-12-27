import json
from enrichment.backup import Backup, import_backup


def test_write_appends_lines(tmp_path):
    b = Backup(str(tmp_path))
    b.write("bible", {"chunk_id": "c1", "stage": "generation"})
    # A new process appends to an earlier run's file.
    Backup(str(tmp_path)).write("bible", {"chunk_id": "c1", "stage": "classification"})
    lines = (tmp_path / "bible.jsonl").read_text().strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["stage"] == "generation"
    assert "ts" in json.loads(lines[0])


def test_import_backup_file_and_dir(tmp_path):
    b = Backup(str(tmp_path))
    b.write("a", {"chunk_id": "a1"})
    b.write("b", {"chunk_id": "b1"})
    file_records = list(import_backup(str(tmp_path / "a.jsonl")))
    assert [r["chunk_id"] for r in file_records] == ["a1"]
    dir_records = list(import_backup(str(tmp_path)))
    assert {r["chunk_id"] for r in dir_records} == {"a1", "b1"}
