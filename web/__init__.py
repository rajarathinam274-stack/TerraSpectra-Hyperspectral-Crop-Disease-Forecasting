"""TerraSpectra research console (web UI and JSON API).

The console is a presentation layer over repository artefacts: it derives
configuration facts from ``config/dataset.yaml``, reads the research notes in
``docs/`` and exposes the guarded inference contract in ``scripts/predict.py``.
It does not train models and does not claim real-data scientific results.
"""
from __future__ import annotations

__all__ = ["__version__"]
__version__ = "1.0.0"
