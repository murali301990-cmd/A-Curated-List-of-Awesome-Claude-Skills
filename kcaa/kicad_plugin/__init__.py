"""KiCad action plugin entry point.

KiCad imports this package from its scripting/plugins directory. When running outside
KiCad (tests, CLI), ``pcbnew`` is unavailable and only the non-UI modules are usable.
"""

from __future__ import annotations

import os

try:
    import pcbnew  # type: ignore
except ImportError:  # not running inside KiCad
    pcbnew = None


if pcbnew is not None:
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
