# RewardSure

Checks whether cardholders received the cashback they were promised. It reads
statement PDFs, recalculates the cashback in SQL from the offer terms, and lists
the differences for a person to review. It also looks up each card on a mock rewards
website and saves a screenshot when the cashback shown there is wrong.

All data is synthetic. This is a prototype in progress and is not production ready.
Milestones 1 and 2 of 5 (data and rules, portal checks) are in place; see [CLAUDE.md](CLAUDE.md).

## Run it

You need Python 3.12 and Docker.

```sh
cp .env.example .env          # then choose a password, in both lines
set -a; . ./.env; set +a
docker compose up -d --wait
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
playwright install chromium

python -m app.cli init-db
python -m app.cli import data/samples/*.pdf
python -m app.cli exceptions
pytest
```

To check the portal, start it in a second terminal and leave it running:

```sh
. .venv/bin/activate
uvicorn portal.app:app --port 8001
```

Then, in the first terminal:

```sh
python -m app.cli check-portal
```

Six of the sample portal's amounts are wrong on purpose, so this should report 6 failures.
Their screenshots go to `evidence/`, which Git ignores.

`python -m data.generate` rewrites the sample statements, and `python -m data.portal`
then rewrites the portal's amounts. See [decisions](docs/decisions.md)
and the [offer terms](terms/offer-v1.md).
