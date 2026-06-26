"""Pydantic schema for evaluation dataset entries."""

from typing import List
from pydantic import BaseModel, Field


class EvalSample(BaseModel):
    """A single evaluation example.

    Attributes:
        query: The user question.
        relevant_sources: List of article citations that should be retrieved
                          (e.g. ["Article 17", "Article 5"]).
        reference_answer: The expected ground-truth answer.
        tier: Whether this is a 'gold' (human-verified) or 'silver' (synthetic) sample.
    """
    query: str
    relevant_sources: List[str] = Field(min_length=1)
    reference_answer: str
    tier: str = Field(pattern="^(gold|silver)$", default="silver")


class EvalDataset(BaseModel):
    """Full evaluation dataset."""
    version: str = Field(description="Dataset version for reproducibility, e.g. '1.0.0'")
    samples: List[EvalSample] = Field(min_length=1)

    def gold_samples(self) -> List[EvalSample]:
        return [s for s in self.samples if s.tier == "gold"]

    def silver_samples(self) -> List[EvalSample]:
        return [s for s in self.samples if s.tier == "silver"]