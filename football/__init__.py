
"""
TipsPesa AI football analysis package.

Imports are lazy to prevent loading unrelated integrations
when individual football modules are imported.
"""

__all__ = ["FootballDataCollector"]


def __getattr__(name):
    if name == "FootballDataCollector":
        from football.data_collector import FootballDataCollector
        return FootballDataCollector

    raise AttributeError(
        f"module {__name__!r} has no attribute {name!r}"
    )
