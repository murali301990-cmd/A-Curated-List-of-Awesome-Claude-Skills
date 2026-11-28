"""KiCad action plugin entry point.

KiCad imports this package from its scripting/plugins directory. When running outside
KiCad (tests, CLI), ``pcbnew`` is unavailable and only the non-UI modules are usable.
"""

from __future__ import annotations

import os

try:
    import pcbnew  # type: ignore
except ImportError:  # KiCad's Python module is not installed
    pcbnew = None


def running_inside_kicad() -> bool:
    """True only inside the KiCad GUI. ``pcbnew`` is importable from any Python that KiCad
    installed into (e.g. the system Python on Linux), but registering an action plugin
    without the KiCad application trips an assert."""
    if pcbnew is None:
        return False
    try:
        import wx  # type: ignore
    except Exception:  # missing, or built for a different Python (fails with AttributeError)
        return False
    return wx.GetApp() is not None


if running_inside_kicad():
    class KiCadAIPlugin(pcbnew.ActionPlugin):
        _frame = None

        def defaults(self):
            self.name = "KiCad AI Assistant"
            self.category = "AI"
            self.description = "Chat with an LLM that can inspect, check and export this project"
            self.show_toolbar_button = True
            icon = os.path.join(os.path.dirname(__file__), "icon.png")
            if os.path.exists(icon):
                self.icon_file_name = icon

        def Run(self):
            import wx  # type: ignore
            from .ui.chat_panel import ChatFrame

            frame = KiCadAIPlugin._frame
            if frame is None or not bool(frame):
                parent = next((w for w in wx.GetTopLevelWindows()
                               if "pcb editor" in w.GetTitle().lower()), None)
                frame = KiCadAIPlugin._frame = ChatFrame(parent)
            frame.Show()
            frame.Raise()

    KiCadAIPlugin().register()
