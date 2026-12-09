from elr.citation_verifier import verify, normalize
from elr.ingest import PaperIndex, Unit


def _idx():
    page = "The genotype score im-\nproved the C statistic from 0.900 to 0.901 (P=0.49)\nin the ﬁnal model."
    return PaperIndex("t", ".", [Unit("paper.pdf#P3", "paper.pdf", "page", "page 3", page, {"page": 3}),
                                 Unit("paper.pdf#P4", "paper.pdf", "page", "page 4", "Other text here about cohorts.", {"page": 4})], [])


def test_normalize_hyphen_ligature():
    assert "improved" in normalize("im-\nproved")
    assert normalize("ﬁnal") == "final"


def test_exact_and_fuzzy():
    idx = _idx()
    assert verify(idx, "paper.pdf#P3", "improved the C statistic from 0.900 to 0.901").ok
    assert verify(idx, "paper.pdf#P3", "improved the C-statistic from 0.900 to 0.901").ok


def test_wrong_location_and_hallucination():
    idx = _idx()
    r = verify(idx, "paper.pdf#P4", "improved the C statistic from 0.900 to 0.901")
    assert r.status == "wrong_location" and r.found_in == "paper.pdf#P3"
    assert verify(idx, "paper.pdf#P3", "the score raised AUC to 0.95 in all cohorts").status == "not_found"
