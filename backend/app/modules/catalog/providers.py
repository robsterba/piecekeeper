"""Pluggable barcode lookup providers (build plan §6, §14).

A provider is a small adapter class behind a name; ``LOOKUP_PROVIDERS`` lists
names in priority order. Zero providers ship by default — a paid UPC API
adapter drops in later by registering here plus an API key setting, with no
changes anywhere else in the codebase (§14 resolved decision 2).

Provider lookup coverage is expected to be poor for puzzles (§13): the
pipeline treats every provider result as an unverified hint, and a miss is a
normal outcome that must never block manual entry.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderMatch:
    """What a provider could tell us about one barcode."""

    brand: str
    title: str
    piece_count: int
    artist: str | None = None
    dimensions: str | None = None
    image_url: str | None = None
    confidence: float = 1.0


class LookupProvider(ABC):
    """Adapter contract: try one barcode, return a match or None.

    Implementations must never raise for "unknown barcode"; raise only for
    conditions a retry could fix (the worker treats a raise as a miss for
    that provider and moves on).
    """

    name: str = "provider"

    @abstractmethod
    async def lookup(self, barcode: str) -> ProviderMatch | None: ...


# Registry of known provider names -> classes. Adapters register themselves
# at import time (tests register fakes here).
_registry: dict[str, type[LookupProvider]] = {}


def register_provider(cls: type[LookupProvider]) -> type[LookupProvider]:
    _registry[cls.name] = cls
    return cls


def configured_providers() -> list[LookupProvider]:
    """Instantiate the providers named in settings, in configured priority order.

    Unknown names are a deployment error: fail fast at call time with a clear
    message rather than silently skipping a configured provider.
    """
    from app.core.config import get_settings

    providers: list[LookupProvider] = []
    for name in get_settings().lookup_providers:
        if name not in _registry:
            raise RuntimeError(
                f"Unknown lookup provider {name!r} in LOOKUP_PROVIDERS "
                f"(known: {sorted(_registry) or 'none'})"
            )
        providers.append(_registry[name]())
    return providers
