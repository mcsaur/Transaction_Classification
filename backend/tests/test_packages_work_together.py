"""Shows that the chosen packages work together on this Python version.

Delete this file when the tests of the real program cover the same ground (M1-02 and M1-03).
"""

from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import create_engine, text


class Amount(BaseModel):
    amount: Decimal


def test_an_amount_stays_exact_through_the_api_and_the_settings_file(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'settings.db'}")
    app = FastAPI()

    @app.post("/amount")
    def save_and_return(body: Amount) -> Amount:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE limits (amount TEXT NOT NULL) STRICT"))
            connection.execute(text("INSERT INTO limits VALUES (:a)"), {"a": str(body.amount)})
            saved = connection.execute(text("SELECT amount FROM limits")).scalar_one()
        return Amount(amount=Decimal(saved))

    response = TestClient(app).post("/amount", json={"amount": "50.10"})

    assert response.json() == {"amount": "50.10"}
    engine.dispose()
