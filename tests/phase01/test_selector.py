import pytest
from selector import score_candidate, rank_candidates, next_best_unevaluated


def make_candidate(k=0.5, align=0.5, blast=0.2, dep=1.0, failed=False):
    return {
        "strategy": "defensive",
        "estimated_kill_rate": k,
        "test_alignment": align,
        "blast_radius_norm": blast,
        "dep_validity": dep,
        "failed": failed,
    }


def test_score_candidate_higher_kill_rate_wins():
    c1 = make_candidate(k=0.9)
    c2 = make_candidate(k=0.5)
    assert score_candidate(c1, "functional") > score_candidate(c2, "functional")


def test_score_candidate_higher_blast_radius_loses():
    c1 = make_candidate(blast=0.1)
    c2 = make_candidate(blast=0.8)
    assert score_candidate(c1, "functional") > score_candidate(c2, "functional")


def test_score_candidate_invalid_dep_loses():
    c1 = make_candidate(dep=1.0)
    c2 = make_candidate(dep=0.0)
    assert score_candidate(c1, "functional") > score_candidate(c2, "functional")


def test_rank_candidates_descending_order():
    candidates = [
        make_candidate(k=0.3),
        make_candidate(k=0.9),
        make_candidate(k=0.6),
    ]
    ranked = rank_candidates(candidates, "functional")
    scores = [c["value_score"] for c in ranked]
    assert scores == sorted(scores, reverse=True)


def test_rank_candidates_sets_value_score():
    candidates = [make_candidate()]
    ranked = rank_candidates(candidates, "functional")
    assert "value_score" in ranked[0]
    assert isinstance(ranked[0]["value_score"], float)


def test_next_best_unevaluated_skips_failed():
    candidates = [
        {**make_candidate(k=0.9), "value_score": 0.9, "failed": True},
        {**make_candidate(k=0.7), "value_score": 0.7, "failed": False},
        {**make_candidate(k=0.5), "value_score": 0.5, "failed": False},
    ]
    next_c = next_best_unevaluated(candidates)
    assert next_c["value_score"] == 0.7


def test_next_best_unevaluated_returns_none_when_all_failed():
    candidates = [
        {**make_candidate(), "value_score": 0.9, "failed": True},
        {**make_candidate(), "value_score": 0.7, "failed": True},
    ]
    assert next_best_unevaluated(candidates) is None


def test_next_best_unevaluated_returns_none_on_empty():
    assert next_best_unevaluated([]) is None


def test_security_class_penalises_blast_radius_more():
    c = make_candidate(k=0.5, blast=0.5)
    score_functional = score_candidate(c, "functional")
    score_security   = score_candidate(c, "security")
    assert score_security < score_functional
