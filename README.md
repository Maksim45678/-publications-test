# Система проверки публикаций кафедры

Проект выполняется в рамках дисциплины «Прикладное программирование
на языке высокого уровня» (РОСБИОТЕХ, кафедра АСУБП).

Автор: Шучков Максим Денисович 26o-090401-ИТ/2

## Переключение веток

```
Лабороторная 1
cd /workspaces/-publications-test
git switch lab1-final
Лабораторная 2
git switch main
Лабораторная 5
git switch pw5
проверка
uv run pytest -q

Папка проекта
Лабораторная 3-4
cd /workspaces/-publications-test

```

## Запуск

```
Лабороторная 1
uv run python main_lab1_backup.py
uv sync
Лабороторная 2
uv run python main.py
Лабороторная 3
python main.py
Лабораторная 4
uv run python prepare.py
Лабораторная 5
uv run python -m checks.pw5_check
```

## Проверка оформления кода

```
Лабороторна 1
grep -c '^name = ' uv.lock
uv sync --locked

Лабороторная 2
uv run ruff check
uv run python -m checks.pw2_check
uv run mypy src main.py
uv run ruff format --check
head -n 10 data/output/rejected.csv
```
## Дополнительно

```
Лабороторная 3
Активируй виртуальное окружение:
source .venv/bin/activate
Проверь активацию:
python --version
```
Сохранение файла
git stash push -u -m "Save generated pw6 files" -- data/output/bonus_verified.csv data/output/review_service.csv
## Лабороторная 6
Активация проекта
cd /workspaces/-publications-test
git switch pw6
source /workspaces/-publications-test/.venv/bin/activate

Проверка окружение :
python --version
git branch --show-current

Запуск сервера
uv run python -m sandbox.mock_server

Запуск лаб
cd /workspaces/-publications-test
source /workspaces/-publications-test/.venv/bin/activate

Свертка
uv run python report.py verify

Свертка КЕШ
uv run python report.py verify

История запуска
uv run python report.py history
