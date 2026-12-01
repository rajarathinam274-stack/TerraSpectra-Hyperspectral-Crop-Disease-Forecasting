from pathlib import Path

import pandas as pd
import pytest
import yaml

from scripts.audit_annotations import validate_genotype_vocabulary


ROOT = Path(__file__).resolve().parents[1]


def test_dataset_config_matches_verified_genotype_vocabulary():
    config = yaml.safe_load((ROOT / "config" / "dataset.yaml").read_text(encoding="utf-8"))
    assert config["experimental_design"]["genotypes"] == ["EPO_67", "EPO_68"]


def test_validate_genotype_vocabulary_accepts_exact_source_values():
    result = validate_genotype_vocabulary(
        pd.Series(["EPO_67", "EPO_68", "EPO_67"]),
        ["EPO_67", "EPO_68"],
    )
    assert result == {
        "configured": ["EPO_67", "EPO_68"],
        "observed": ["EPO_67", "EPO_68"],
        "matches": True,
    }


def test_validate_genotype_vocabulary_rejects_config_drift():
    with pytest.raises(ValueError, match="does not match"):
        validate_genotype_vocabulary(
            pd.Series(["EPO_67", "EPO_68"]),
            ["EPO_067", "EPO_068"],
        )


def test_validate_genotype_vocabulary_rejects_empty_configuration():
    with pytest.raises(ValueError, match="at least one"):
        validate_genotype_vocabulary(pd.Series(["EPO_67"]), [])
