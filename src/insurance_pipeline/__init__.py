"""Multimodal Insurance Claim Verification pipeline.

Namespace package for the whole system. The first subpackage is :mod:`ingestion`,
which normalizes the raw car-damage datasets into a unified record schema; later
stages (detection, severity, cross-modal consistency, dedup, tampering,
recommendation) live as sibling subpackages.
"""

__version__ = "0.1.0"
