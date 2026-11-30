"""Сопоставление авторов без ORCID со справочником сотрудников."""

import re

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

from src.criteria import Matching
from src.matching import AUTO, REVIEW, assign

# транслитерация, использованная в выгрузке публикаций
ONE_LETTER = dict(zip("абвгдезийклмнопрстуфыэ", "abvgdeziyklmnoprstufye"))
TRANSLIT = str.maketrans(
    ONE_LETTER
    | {"ё": "e", "ж": "zh", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh"}
    | {"щ": "shch", "ъ": "", "ь": "", "ю": "yu", "я": "ya"}
)


def translit(text: str) -> str:
    """Записывает русский текст латиницей."""
    return text.lower().translate(TRANSLIT)


def author_key(author: str) -> str:
    """Запись автора «Фамилия И. О.» -> «фамилия ио»."""
    text = author.lower().replace("ё", "е")
    text = re.sub(r"[^\w\s]", " ", text)
    words = text.split()

    if not words:
        return ""

    return f"{words[0]} {''.join(words[1:])}"


def staff_keys(full_name: str) -> tuple[str, str]:
    """ФИО сотрудника -> запись кириллицей и латиницей."""
    surname, name, patronymic = full_name.lower().replace("ё", "е").split()
    cyrillic = f"{surname} {name[0]}{patronymic[0]}"
    initials = translit(name)[0] + translit(patronymic)[0]
    return cyrillic, f"{translit(surname)} {initials}"


def name_scores(authors: list[str], staff: pd.DataFrame) -> np.ndarray:
    """Сходство каждого автора с каждым сотрудником, %."""
    if not authors or staff.empty:
        return np.zeros((len(authors), len(staff)))

    keys = [staff_keys(name) for name in staff["full_name"]]
    query = [author_key(author) for author in authors]

    cyrillic = process.cdist(
        query,
        [key[0] for key in keys],
        scorer=fuzz.ratio,
    )

    latin = process.cdist(
        query,
        [key[1] for key in keys],
        scorer=fuzz.ratio,
    )

    return np.maximum(cyrillic, latin)


def match_authors(
    candidates: pd.DataFrame,
    found: pd.DataFrame,
    staff: pd.DataFrame,
    rules: Matching,
) -> pd.DataFrame:
    """Авторы без ORCID -> сотрудники кафедры внутри каждой публикации.

    candidates — авторы без ORCID (doi, author); found — сотрудники,
    уже найденные по ORCID (doi, staff_id): им пара не назначается.
    """
    columns = ["doi", "author", "staff_id", "full_name", "score", "status"]

    required_candidates = {"doi", "author"}
    required_found = {"doi", "staff_id"}
    required_staff = {"staff_id", "full_name"}

    if not required_candidates.issubset(candidates.columns):
        raise ValueError("В таблице авторов отсутствуют doi или author")

    if not required_found.issubset(found.columns):
        raise ValueError("В найденных по ORCID отсутствуют doi или staff_id")

    if not required_staff.issubset(staff.columns):
        raise ValueError(
            "В справочнике сотрудников отсутствуют необходимые столбцы"
        )

    candidates = candidates.dropna(subset=["doi", "author"])

    if candidates.empty or staff.empty:
        return pd.DataFrame(columns=columns)

    # Сотрудники, уже найденные по ORCID в каждой публикации.
    used_by_doi = (
        found.groupby("doi")["staff_id"].agg(set).to_dict()
        if not found.empty
        else {}
    )

    records = []

    for doi, group in candidates.groupby("doi", sort=False):
        available = staff.loc[
            ~staff["staff_id"].isin(used_by_doi.get(doi, set()))
        ].reset_index(drop=True)

        if available.empty:
            continue

        author_list = group["author"].astype(str).tolist()
        scores = name_scores(author_list, available)

        # Каждому автору и сотруднику назначается не более одной пары.
        pairs = assign(scores)

        for author_index, staff_index in pairs:
            score = float(scores[author_index, staff_index])

            if score < rules.author_review:
                continue

            status = AUTO if score >= rules.author_accept else REVIEW
            employee = available.iloc[staff_index]

            records.append(
                {
                    "doi": doi,
                    "author": author_list[author_index],
                    "staff_id": employee["staff_id"],
                    "full_name": employee["full_name"],
                    "score": score,
                    "status": status,
                }
            )

    return pd.DataFrame(records, columns=columns)


def name_rows(
    accepted: pd.DataFrame,
    authorships: pd.DataFrame,
    names: pd.DataFrame,
) -> pd.DataFrame:
    """Строки «публикация — сотрудник — сумма» для найденных по ФИО."""
    columns = [
        "doi",
        "year",
        "level",
        "n_authors",
        "pub_amount",
        "staff_id",
        "full_name",
        "amount",
    ]

    if names.empty or accepted.empty:
        return pd.DataFrame(columns=columns)

    required_accepted = {"doi", "year", "level", "pub_amount"}
    required_authorships = {"doi", "author"}
    required_names = {"doi", "staff_id", "full_name"}

    if not required_accepted.issubset(accepted.columns):
        raise ValueError(
            "В таблице публикаций отсутствуют необходимые столбцы"
        )

    if not required_authorships.issubset(authorships.columns):
        raise ValueError("В таблице авторов отсутствуют необходимые столбцы")

    if not required_names.issubset(names.columns):
        raise ValueError(
            "В таблице найденных сотрудников отсутствуют необходимые столбцы"
        )

    # Число авторов включает всех авторов, в том числе без ORCID.
    author_counts = (
        authorships.groupby("doi").size().rename("n_authors").reset_index()
    )

    result = names[["doi", "staff_id", "full_name"]].merge(
        accepted[["doi", "year", "level", "pub_amount"]],
        on="doi",
        how="inner",
        validate="many_to_one",
    )

    result = result.merge(
        author_counts,
        on="doi",
        how="left",
        validate="many_to_one",
    )

    if result["n_authors"].isna().any() or (result["n_authors"] <= 0).any():
        raise ValueError("Не удалось определить число авторов публикации")

    result["n_authors"] = result["n_authors"].astype("int64")
    result["amount"] = (result["pub_amount"] // result["n_authors"]).astype(
        "int64"
    )

    return result[columns].reset_index(drop=True)
