"""AnimLoco MCP Toolset package for UE 5.8 ToolsetRegistry.

Keep top-level import safe outside Unreal so ``animloco.core`` stays testable
offline without requiring ``toolset_registry`` or ``unreal``.
"""

__all__ = ["toolsets"]


def __getattr__(name: str):
    if name == "toolsets":
        import importlib
        mod = importlib.import_module("animloco.toolsets")
        globals()["toolsets"] = mod
        return mod
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
