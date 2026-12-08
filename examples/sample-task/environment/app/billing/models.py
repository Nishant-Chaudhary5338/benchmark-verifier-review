from dataclasses import dataclass


@dataclass(frozen=True)
class Customer:
    id: str
    tier: str  # "standard" or "gold"
