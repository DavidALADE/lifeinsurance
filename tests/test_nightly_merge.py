"""Section 8: the kept visitor book outlives the gateway's 90-day deletion and holds only known, anonymised fields."""

from scripts.nightly import merge


def pol(i, **kw):
    return {"id": f"V-{i:016x}", "issued_at": "2026-12-18", "status": "in_force", "closure": None, **kw}


def test_merge_keeps_deleted_policies_updates_ended_ones_and_drops_unknown_fields():
    kept = [pol(1), pol(2)]
    export = {"policies": [pol(2, status="cancelled", closure={"type": "cancelled"}), pol(3, name="Sam", email="x@y"),
                           {"id": "1234567890", "status": "in_force"}]}
    book, intake = merge(kept, export)
    assert [p["id"][-1] for p in book] == ["1", "2", "3"]
    assert book[1]["status"] == "cancelled"
    assert "name" not in book[2] and "email" not in book[2]
    assert intake == {"export_ok": True, "added": 1, "updated": 1, "kept": 3}


def test_merge_without_an_export_runs_on_the_kept_book():
    book, intake = merge([pol(1)], None)
    assert len(book) == 1 and intake["export_ok"] is False
