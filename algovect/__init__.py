"""Algovect core: broker-agnostic execution, deterministic risk, reconciliation.

Every order follows one path: strategy proposal -> RiskEngine -> Broker adapter
-> journal. No LLM sits on that path, and launch is paper-only.
"""
__version__ = "0.1.0"
