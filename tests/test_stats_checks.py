from elr.stats_checks import grim, statcheck, within_tolerance


def test_grim():
    assert grim(5.19, 28).passed is False     # 145.32/28 impossible
    assert grim(5.18, 28).passed is True      # 145/28 = 5.1786


def test_statcheck():
    assert statcheck("t", 2.20, 0.03, df1=48).passed
    r = statcheck("t", 1.20, 0.03, df1=48)
    assert r.passed is False and "DECISION ERROR" in r.detail


def test_tolerance():
    assert within_tolerance(0.900, 0.901).passed
    assert not within_tolerance(0.60, 0.70).passed


def test_bad_stat_tests_do_not_crash():
    from elr.pipeline import review_claim
    from elr.ingest import PaperIndex, Unit
    from tests.test_pipeline_offline import Fake
    idx = PaperIndex("t", ".", [Unit("paper.pdf#P1", "paper.pdf", "page", "page 1", "Survival differed (P<0.001).", {"page": 1})], [])
    c = {"id": "C1", "claim": "Survival differed", "reported_values": [],
         "stat_tests": [{"test": "p", "value": 0.001, "p": 0.001, "comparator": "<"}, {"test": "t", "value": "x", "p": 0.03}],
         "testable_with_data": False}
    r = review_claim(Fake(), idx, c, [])
    assert r["stat_checks"] == []
