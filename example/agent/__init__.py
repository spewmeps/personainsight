"""Lazy imports keep test discovery and configuration independent of LangChain."""

__all__ = ["ask", "guide"]


def __getattr__(name):
    if name in __all__:
        from . import runtime

        return getattr(runtime, name)
    raise AttributeError(name)
