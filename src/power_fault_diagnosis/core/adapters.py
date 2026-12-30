"""Interfaces shared by instrument and simulator adapters."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class Adapter(Protocol):
    @property
    def adapter_id(self) -> str: ...

    def capabilities(self) -> frozenset[str]: ...


@runtime_checkable
class WaveformImporter(Adapter, Protocol):
    def import_dataset(self, source: str) -> str:
        """Import a source file and return the normalized dataset directory."""
        ...
