__all__ = []


def _safe_import(module_name: str, symbol: str) -> None:
    try:
        module = __import__(f"{__name__}.{module_name}", fromlist=[symbol])
        globals()[symbol] = getattr(module, symbol)
        __all__.append(symbol)
    except Exception:
        # Some agent modules rely on newer Python syntax or optional deps.
        # Keep package importable so the working agents remain available.
        pass


_safe_import("reddit_agent", "RedditAgent")
_safe_import("web_scraper_agent", "WebScraperAgent")
_safe_import("email_agent", "EmailAgent")
_safe_import("image_agent", "ImageAgent")
_safe_import("youtube_agent", "YouTubeAgent")
_safe_import("analyst_agent", "AnalystAgent")
_safe_import("script_writer_agent", "ScriptWriterAgent")
_safe_import("vision_agent", "VisionAgent")
_safe_import("editing_brain_agent", "EditingBrainAgent")
