"""Settings dialog (wxPython)."""

from __future__ import annotations

import wx  # type: ignore

from .. import settings as settings_mod
from ..settings import DEFAULT_MODELS, Settings

EFFORTS = ["low", "medium", "high", "xhigh", "max"]


class SettingsDialog(wx.Dialog):
    def __init__(self, parent, current: Settings):
        super().__init__(parent, title="kcaa Settings", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.current = current
        grid = wx.FlexGridSizer(cols=2, vgap=6, hgap=8)
        grid.AddGrowableCol(1)

        def row(label, ctrl):
            grid.Add(wx.StaticText(self, label=label), 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(ctrl, 1, wx.EXPAND)
            return ctrl

        self.provider = row("Provider", wx.Choice(self, choices=list(DEFAULT_MODELS)))
        self.provider.SetStringSelection(current.provider)
        self.provider.Bind(wx.EVT_CHOICE, self._on_provider)
        self.model = row("Model", wx.TextCtrl(self, value=current.model))
        self.api_key = row("API key (blank = env var)",
                           wx.TextCtrl(self, value=current.api_key, style=wx.TE_PASSWORD))
        self.base_url = row("Base URL (optional)", wx.TextCtrl(self, value=current.base_url))
        self.effort = row("Effort (Anthropic)", wx.Choice(self, choices=EFFORTS))
        self.effort.SetStringSelection(current.effort)
        self.max_iter = row("Max tool iterations", wx.SpinCtrl(self, min=1, max=200, initial=current.max_iterations))
        self.python = row("Python with kcaa", wx.TextCtrl(self, value=current.python_path))
        self.confirm = row("Confirm file writes", wx.CheckBox(self))
        self.confirm.SetValue(current.confirm_writes)
        self.jar = row("FreeRouting jar", wx.FilePickerCtrl(self, path=current.freerouting_jar,
                                                             wildcard="*.jar"))
        self.java = row("Java executable", wx.TextCtrl(self, value=current.java_path))

        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(grid, 1, wx.EXPAND | wx.ALL, 12)
        outer.Add(self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizerAndFit(outer)
        self.SetMinSize((520, -1))

    def _on_provider(self, _evt):
        self.model.SetValue(DEFAULT_MODELS[self.provider.GetStringSelection()])

    def result(self) -> Settings:
        return Settings(
            provider=self.provider.GetStringSelection(),
            model=self.model.GetValue().strip(),
            api_key=self.api_key.GetValue().strip(),
            base_url=self.base_url.GetValue().strip(),
            effort=self.effort.GetStringSelection(),
            max_tokens=self.current.max_tokens,
            max_iterations=self.max_iter.GetValue(),
            python_path=self.python.GetValue().strip(),
            confirm_writes=self.confirm.GetValue(),
            freerouting_jar=self.jar.GetPath(),
            java_path=self.java.GetValue().strip() or "java",
        )


def edit_settings(parent, current: Settings) -> Settings | None:
    dlg = SettingsDialog(parent, current)
    try:
        if dlg.ShowModal() != wx.ID_OK:
            return None
        new = dlg.result()
        problems = new.validate()
        if problems:
            wx.MessageBox("\n".join(problems), "kcaa", wx.ICON_WARNING)
            return None
        settings_mod.save(new)
        return new
    finally:
        dlg.Destroy()
