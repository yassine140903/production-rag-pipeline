"""Tests for evaluation dataset schema and loader."""

import json
import pytest
from pathlib import Path
from pydantic import ValidationError
from models.eval_sample import EvalSample, EvalDataset
from pipelines.evaluation.dataset_loader import load_eval_dataset


# --- Schema validation ---

class TestEvalSample:
    def test_valid_sample(self):
        s = EvalSample(
            query="What is the right to erasure?",
            relevant_sources=["Article 17"],
            reference_answer="The right to erasure allows individuals to request deletion of their personal data.",
        )
        assert s.tier == "silver"  # default

    def test_gold_tier(self):
        s = EvalSample(
            query="test",
            relevant_sources=["Article 1"],
            reference_answer="test answer",
            tier="gold",
        )
        assert s.tier == "gold"

    def test_invalid_tier_rejected(self):
        with pytest.raises(ValidationError):
            EvalSample(
                query="test",
                relevant_sources=["Article 1"],
                reference_answer="test",
                tier="bronze",
            )

    def test_empty_relevant_sources_rejected(self):
        with pytest.raises(ValidationError):
            EvalSample(
                query="test",
                relevant_sources=[],
                reference_answer="test",
            )


class TestEvalDataset:
    def _make_dataset(self, tiers=None):
        if tiers is None:
            tiers = ["gold", "silver", "silver"]
        samples = [
            EvalSample(
                query=f"question {i}",
                relevant_sources=[f"Article {i}"],
                reference_answer=f"answer {i}",
                tier=t,
            )
            for i, t in enumerate(tiers)
        ]
        return EvalDataset(version="1.0.0", samples=samples)

    def test_gold_filter(self):
        ds = self._make_dataset(["gold", "silver", "gold"])
        assert len(ds.gold_samples()) == 2

    def test_silver_filter(self):
        ds = self._make_dataset(["gold", "silver", "silver"])
        assert len(ds.silver_samples()) == 2

    def test_empty_samples_rejected(self):
        with pytest.raises(ValidationError):
            EvalDataset(version="1.0.0", samples=[])

    def test_missing_version_rejected(self):
        with pytest.raises(ValidationError):
            EvalDataset(samples=[
                EvalSample(
                    query="q", relevant_sources=["Article 1"], reference_answer="a"
                )
            ])


# --- Loader ---

class TestDatasetLoader:
    def test_load_valid_file(self, tmp_path):
        data = {
            "version": "1.0.0",
            "samples": [
                {
                    "query": "What is Article 5?",
                    "relevant_sources": ["Article 5"],
                    "reference_answer": "Article 5 defines the principles of data processing.",
                    "tier": "gold",
                }
            ],
        }
        file = tmp_path / "eval_dataset.json"
        file.write_text(json.dumps(data), encoding="utf-8")

        ds = load_eval_dataset(file)
        assert len(ds.samples) == 1
        assert ds.samples[0].tier == "gold"

    def test_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            load_eval_dataset("nonexistent.json")

    def test_invalid_schema_raises(self, tmp_path):
        bad_data = {"version": "1.0.0", "samples": [{"query": "test"}]}
        file = tmp_path / "bad.json"
        file.write_text(json.dumps(bad_data), encoding="utf-8")

        with pytest.raises(ValidationError):
            load_eval_dataset(file)