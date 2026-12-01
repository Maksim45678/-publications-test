import numpy as np
import pandas as pd
import pytest

from src.authors import match_authors, name_rows, name_scores
from src.criteria import Matching
from src.fund import best_share, payments, person_totals
from src.matching import (
    AUTO,
    NOT_FOUND,
    REVIEW,
    by_issn,
    classify,
    normalize_title,
    quality,
)
from src.models import Journal, Publication


def make_rules():
    return Matching(
        auto_accept=95,
        manual_review=85,
        author_accept=100,
        author_review=95,
        abbreviations={"j": "journal", "вестн": "вестник"},
    )


def test_normalize_yo():
    assert normalize_title("Учёные записки", {}) == "ученые записки"


def test_normalize_punctuation():
    assert normalize_title(
        "Food Science: Theory, Practice", {}
    ) == "food science theory practice"


def test_normalize_ampersand():
    assert normalize_title(
        "Food & Nutrition", {}
    ) == "food and nutrition"


def test_normalize_abbreviations():
    assert normalize_title(
        "J. of Food Science", {"j": "journal"}
    ) == "journal of food science"


def test_classify_numbers():
    assert classify(99, False, make_rules()) == NOT_FOUND


def test_classify_accept_boundary():
    assert classify(95, True, make_rules()) == AUTO


def test_classify_review_zone():
    assert classify(94, True, make_rules()) == REVIEW


def test_by_issn():
    journal = Journal(
        title="Journal of Testing",
        issns=["1234-5678"],
    )
    publication = Publication(
        title="Research article",
        journal_title="Other journal",
        issns=["1234-5678"],
    )

    _, matched, confidence = by_issn(
        publication, {"1234-5678": journal}
    )

    assert matched is journal
    assert confidence == 1.0


def test_quality_recall_denominator():
    found = pd.DataFrame({
        "container_title": ["a", "b", "c", "d"],
        "journal_id": ["J1", "J2", "J3", "J4"],
        "score": [100, 96, 90, 99],
        "same_numbers": [True, True, True, False],
    })

    labels = pd.DataFrame({
        "container_title": ["a", "b", "c", "d"],
        "journal_id": ["J1", "J1", "J3", None],
    })

    precision, recall = quality(found, labels, 95)

    assert precision == pytest.approx(0.5)
    assert recall == pytest.approx(1 / 3)


def test_author_latin_transliteration():
    staff = pd.DataFrame({
        "staff_id": ["S1"],
        "full_name": ["Воробьёв Юрий Петрович"],
    })

    scores = name_scores(["Vorobev Y.P."], staff)

    assert scores.shape == (1, 1)
    assert scores[0, 0] == pytest.approx(100)


def test_authors_exclude_orcid():
    staff = pd.DataFrame({
        "staff_id": ["S1"],
        "full_name": ["Воробьёв Юрий Петрович"],
    })

    candidates = pd.DataFrame({
        "doi": ["d1"],
        "author": ["Vorobev Y.P."],
    })

    found = pd.DataFrame({
        "doi": ["d1"],
        "staff_id": ["S1"],
    })

    result = match_authors(
        candidates, found, staff, make_rules()
    )

    assert result.empty


def test_authors_review_threshold():
    staff = pd.DataFrame({
        "staff_id": ["S1"],
        "full_name": ["Иванов Иван Иванович"],
    })

    candidates = pd.DataFrame({
        "doi": ["d1"],
        "author": ["Иванов И."],
    })

    found = pd.DataFrame(columns=["doi", "staff_id"])

    result = match_authors(
        candidates, found, staff, make_rules()
    )

    assert result.empty


def test_name_rows_divides_all_authors():
    accepted = pd.DataFrame({
        "doi": ["d1"],
        "year": [2025],
        "level": [2],
        "pub_amount": [30000],
    })

    authorships = pd.DataFrame({
        "doi": ["d1"] * 7,
        "author": [f"Author {i}" for i in range(7)],
    })

    names = pd.DataFrame({
        "doi": ["d1"],
        "staff_id": ["S1"],
        "full_name": ["Иванов Иван Иванович"],
    })

    result = name_rows(accepted, authorships, names)

    assert result.iloc[0]["n_authors"] == 7
    assert result.iloc[0]["amount"] == 4285


def test_person_totals_respects_cap():
    rows = pd.DataFrame({
        "staff_id": ["S1", "S1", "S2"],
        "full_name": ["Иванов И.И.", "Иванов И.И.", "Петров П.П."],
        "amount": [60000, 52500, 30000],
    })

    result = person_totals(rows, 100000)
    indexed = result.set_index("staff_id")

    assert indexed.loc["S1", "accrued"] == 112500
    assert indexed.loc["S1", "capped"] == 100000
    assert indexed.loc["S2", "capped"] == 30000


def test_best_share_respects_fund():
    share = best_share(np.array([50000, 50000]), 60000)

    assert share == pytest.approx(0.6)


def test_payments_truncate_fractional_rubles():
    totals = pd.DataFrame({
        "capped": [33333, 50000],
    })

    result = payments(totals, 0.33333, 60000)

    assert result["share"].tolist() == [0.3333, 0.3333]
    assert result["paid"].tolist() == [11109, 16665]
    assert result["paid"].sum() <= 60000
