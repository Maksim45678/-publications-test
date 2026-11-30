"""Демонстрация потери ведущих нулей в CSV и сохранения типов в Parquet."""

from pathlib import Path
import tempfile

import pandas as pd

from src.tables import check_share, normalize_issn_column


SAMPLE = pd.DataFrame(
    {
        "journal_id": ["J1", "J2", "J3"],
        "issn_print": ["0040-6090", "2587-120X", "0378-5955"],
        "issn_online": [None, None, None],
    }
)


def main() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        csv_path = root / "journals.csv"
        parquet_path = root / "journals.parquet"
        SAMPLE.to_csv(csv_path, index=False)
        SAMPLE.to_parquet(parquet_path, index=False)

        csv_default = pd.read_csv(csv_path)
        csv_as_text = pd.read_csv(
            csv_path,
            dtype={"issn_print": "string", "issn_online": "string"},
        )
        parquet = pd.read_parquet(parquet_path)

        print("CSV без dtype:", csv_default["issn_print"].tolist())
        print("CSV с dtype=str:", csv_as_text["issn_print"].tolist())
        print("Parquet:", parquet["issn_print"].tolist())
        normalized = normalize_issn_column(csv_default["issn_print"])
        print("После чтения CSV без типа:", normalized.tolist())
        try:
            check_share(int(normalized.notna().sum()), len(normalized), 0.9)
        except ValueError as error:
            print(f"Проверка качества остановила обработку: {error}")


if __name__ == "__main__":
    main()
