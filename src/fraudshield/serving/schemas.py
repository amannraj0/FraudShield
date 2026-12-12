"""Request/response contracts. Pydantic rejects malformed input before it reaches the model."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_PCA = {f"V{i}": (float, Field(..., ge=-100, le=100, description=f"Anonymised PCA component {i}")) for i in range(1, 29)}


class TransactionBase(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"transaction_id": "t-1001", "Time": 41_234.0, "Amount": 149.62, **{f"V{i}": 0.0 for i in range(1, 29)}}]}
    )

    transaction_id: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")
    Time: float = Field(..., ge=0, le=10_000_000, description="Seconds since the first transaction in the dataset")
    Amount: float = Field(..., ge=0, le=1_000_000, description="Transaction amount in euros")

    @field_validator("*", mode="before")
    @classmethod
    def _finite(cls, v):
        if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
            raise ValueError("must be a finite number")
        return v


# Build the class with V1..V28 as required fields.
Transaction = type("Transaction", (TransactionBase,), {"__annotations__": {k: v[0] for k, v in _PCA.items()}, **{k: v[1] for k, v in _PCA.items()}, "__module__": __name__})


class Reason(BaseModel):
    feature: str
    contribution: float = Field(..., description="Push towards fraud (+) or legitimate (-), in log-odds")
    value: float


class Prediction(BaseModel):
    transaction_id: str | None
    fraud_probability: float
    decision: Literal["approve", "review"]
    threshold: float
    model_version: int
    served_by: Literal["production", "candidate", "challenger"]
    shadow: dict | None = None
    reasons: list[Reason] = []
    latency_ms: float


class BatchRequest(BaseModel):
    transactions: list[Transaction] = Field(..., min_length=1, max_length=500)  # type: ignore[valid-type]
    explain: bool = False


class BatchResponse(BaseModel):
    predictions: list[Prediction]
    latency_ms: float
