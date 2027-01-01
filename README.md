# RewardSure

Checks whether cardholders received the cashback they were promised. It reads
statement PDFs, recalculates the cashback in SQL from the offer terms, and lists
the differences for a person to review.

All data is synthetic. This is a prototype in progress and is not production ready.
Milestone 1 of 5 (data and rules) is in place; see [CLAUDE.md](CLAUDE.md).

## Run it

You need Python 3.12 and Docker.

```sh
cp .env.example .env          # then choose a password, in both lines
set -a; . ./.env; set +a
docker compose up -d --wait
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python -m app.cli init-db
python -m app.cli import data/samples/*.pdf
python -m app.cli exceptions
pytest
```

`python -m data.generate` rewrites the samples. See [decisions](docs/decisions.md)
and the [offer terms](terms/offer-v1.md).
