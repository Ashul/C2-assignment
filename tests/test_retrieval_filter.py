import pytest

from app.retrieval.hybrid import search
from app.retrieval.store import all_visible_metadata, get_chunks

QUERIES = [
    "salary band", "Band C salary range", "annual leave days", "24 days annual leave", "disciplinary stages",
    "investigation working days", "appeal", "meal allowance", "budget approval limits", "record retention",
    "business class flight", "vendor quotes", "parental leave", "sick leave certificate", "carry over leave",
    "bonus review", "month-end close", "segregation of duties", "expense receipts", "overspend",
]


def test_general_never_sees_restricted(stub_index):
    for q in QUERIES:
        hits = search("general", q, k=10, threshold=False)
        assert hits
        assert all(h.team == "all" for h in hits), q
        assert not any(h.doc_id.startswith(("hr-", "finance-")) for h in hits), q


def test_finance_never_sees_hr(stub_index):
    for q in QUERIES:
        hits = search("finance", q, k=10, threshold=False)
        assert not any(h.team == "hr" for h in hits), q
        assert any(h.team == "finance" for h in search("finance", "meal allowance", k=10, threshold=False))


def test_hr_gets_latest_leave_only(stub_index):
    hits = search("hr", "annual leave days", k=10, threshold=False)
    assert hits[0].chunk_id == "hr-leave-policy@2.0#annual-leave"
    assert not any(h.version == "1.0" and h.doc_id == "hr-leave-policy" for h in hits)
    sup = search("hr", "annual leave days", k=10, include_superseded=True, threshold=False)
    assert any(h.version == "1.0" for h in sup)


def test_lookup_filters(stub_index):
    assert get_chunks("general", "hr-salary-bands") == []
    assert get_chunks("hr", "hr-salary-bands")
    assert not any(m["team"] == "hr" for m in all_visible_metadata("finance"))


def test_unknown_team_rejected(stub_index):
    with pytest.raises(ValueError):
        search("admin", "x")
