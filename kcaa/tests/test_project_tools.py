import os
import unittest
from unittest import mock

from tests.helpers import BUCK, copy_buck_project
from kcaa import context
from kcaa.config import reset_config
from kcaa.tools import export, pcb, project, schematic


class ContextTests(unittest.TestCase):
    def tearDown(self):
        context.clear_project()
        reset_config()

    def test_from_dir_and_file(self):
        for p in (BUCK, BUCK / "buck.kicad_pro", BUCK / "buck.kicad_pcb"):
            ctx = context.ProjectContext.from_path(p)
            self.assertEqual(ctx.name, "buck")
            self.assertEqual(ctx.schematic.name, "buck.kicad_sch")
            self.assertEqual(ctx.pcb.name, "buck.kicad_pcb")

    def test_missing_project(self):
        with mock.patch.dict(os.environ, {"KCAA_PROJECT_DIR": ""}):
            reset_config()
            with self.assertRaises(context.NoProjectError):
                context.get_project()

    def test_env_project(self):
        with mock.patch.dict(os.environ, {"KCAA_PROJECT_DIR": str(BUCK)}):
            reset_config()
            self.assertEqual(context.get_project().name, "buck")

    def test_bad_path(self):
        with self.assertRaises(FileNotFoundError):
            context.set_project(BUCK / "nope")


class SchematicTests(unittest.TestCase):
    def setUp(self):
        context.set_project(BUCK)

    def tearDown(self):
        context.clear_project()

    def test_components_hierarchy_and_sorting(self):
        refs = [c["reference"] for c in schematic.list_components()]
        self.assertEqual(refs, ["C2", "C10", "L1", "R1", "R2", "R9", "U1"])

    def test_power_symbols_optional(self):
        refs = [c["reference"] for c in schematic.list_components(include_power=True)]
        self.assertIn("#PWR01", refs)

    def test_get_component(self):
        u1 = schematic.get_component("u1")
        self.assertEqual(u1["value"], "TPS54331")
        self.assertEqual(u1["fields"]["MPN"], "TPS54331DR")
        r1 = schematic.get_component("R1")
        self.assertEqual(r1["sheet"], "feedback.kicad_sch")
        with self.assertRaises(ValueError):
            schematic.get_component("Q99")

    def test_bom_groups_and_skips_dnp(self):
        bom = schematic.generate_bom()
        caps = next(l for l in bom if l["value"] == "22uF")
        self.assertEqual(caps["quantity"], 2)
        self.assertEqual(caps["references"], ["C2", "C10"])
        self.assertFalse(any("R9" in l["references"] for l in bom))

    def test_labels(self):
        labels = schematic.list_net_labels()
        self.assertEqual(labels["global_label"], ["VOUT_5V"])
        self.assertEqual(labels["hierarchical_label"], ["FB"])
        self.assertEqual(labels["power"], ["+12V", "GND"])
        self.assertIn('note "quoted" name', labels["label"])


class PcbAndProjectTests(unittest.TestCase):
    def setUp(self):
        context.set_project(BUCK)

    def tearDown(self):
        context.clear_project()

    def test_board_summary(self):
        s = pcb.get_board_summary()
        self.assertEqual(s["copper_layers"], ["F.Cu", "B.Cu"])
        self.assertEqual(s["outline"]["width_mm"], 60)
        self.assertEqual(s["outline"]["height_mm"], 40)
        self.assertEqual(s["footprint_count"], 3)
        self.assertEqual(s["net_count"], 4)
        self.assertEqual(s["via_count"], 1)
        self.assertEqual(s["zone_count"], 1)
        self.assertEqual(s["track_length_mm"], 25.0)
        self.assertEqual(s["track_widths_mm"], {0.25: 1, 1.5: 2})
        self.assertEqual(s["board_thickness_mm"], 1.6)

    def test_footprints_kicad6_and_layer_filter(self):
        fps = pcb.list_footprints()
        self.assertEqual({f["reference"] for f in fps}, {"U1", "L1", "C10"})
        self.assertEqual([f["reference"] for f in pcb.list_footprints("B.Cu")], ["C10"])

    def test_project_info(self):
        info = project.get_project_info()
        self.assertEqual(info["design_rules"]["min_track_width"], 0.2)
        self.assertNotIn("solder_mask_to_copper_clearance", info["design_rules"])
        self.assertEqual(info["net_classes"][1]["track_width"], 1.5)

    def test_list_files(self):
        names = {f["path"] for f in project.list_project_files()}
        self.assertTrue({"buck.kicad_pro", "buck.kicad_sch", "feedback.kicad_sch"} <= names)


class ExportTests(unittest.TestCase):
    """kicad-cli is mocked; we verify the command lines and report summarising."""

    def setUp(self):
        self.proj = copy_buck_project()
        context.set_project(self.proj)
        from kcaa.utils import kicad_cli
        self.cfg = mock.patch.object(kicad_cli, "get_config")
        self.cfg.start().return_value.kicad_cli = "/fake/kicad-cli"
        self.ver = mock.patch.object(kicad_cli, "cli_version_string", return_value="9.0.2")
        self.ver.start()

    def tearDown(self):
        mock.patch.stopall()
        context.clear_project()
        reset_config()

    def test_old_kicad_cli_gets_clear_error(self):
        from kcaa.utils import kicad_cli
        self.ver.stop()
        with mock.patch.object(kicad_cli, "cli_version_string", return_value="7.0.11"), \
                mock.patch.object(export, "run_kicad_cli") as run:
            for fn in (export.run_drc, export.run_erc, export.export_bom_csv):
                with self.subTest(fn=fn.__name__), self.assertRaises(kicad_cli.KiCadVersionError) as cm:
                    fn()
                self.assertIn("KiCad 8.0 or newer", str(cm.exception))
                self.assertIn("7.0.11", str(cm.exception))
            run.assert_not_called()
        self.ver.start()

    def test_load_failure_hint(self):
        from kcaa.utils.kicad_cli import CliResult
        d = CliResult(["kicad-cli"], 3, "Failed to load schematic file", "").as_dict()
        self.assertIn("newer KiCad", d["hint"])
        self.assertNotIn("hint", CliResult(["kicad-cli"], 0, "", "").as_dict())

    def _fake_cli(self, report_json=None):
        def fake(args, timeout=300):
            from kcaa.utils.kicad_cli import CliResult
            if report_json is not None and "-o" in args:
                out = args[args.index("-o") + 1]
                with open(out, "w") as fh:
                    fh.write(report_json)
            return CliResult(["kicad-cli", *args], 0, "ok", "")
        return fake

    def test_drc_summary(self):
        report = ('{"violations": [{"type": "clearance", "severity": "error", "description": "x",'
                  ' "items": [{"description": "Track [SW]"}]}],'
                  ' "unconnected_items": [{"type": "unconnected_items", "severity": "error"}]}')
        with mock.patch.object(export, "run_kicad_cli", side_effect=self._fake_cli(report)) as m:
            res = export.run_drc()
        args = m.call_args[0][0]
        self.assertEqual(args[:2], ["pcb", "drc"])
        self.assertIn("--schematic-parity", args)
        self.assertEqual(res["summary"]["total"], 2)
        self.assertEqual(res["summary"]["by_severity"], {"error": 2})

    def test_erc_groups_by_sheet(self):
        report = '{"sheets": [{"violations": [{"type": "pin_not_connected", "severity": "warning"}]}]}'
        with mock.patch.object(export, "run_kicad_cli", side_effect=self._fake_cli(report)):
            res = export.run_erc()
        self.assertEqual(res["summary"]["by_type"], {"pin_not_connected": 1})

    def test_read_only_blocks_exports(self):
        with mock.patch.dict(os.environ, {"KCAA_READ_ONLY": "1"}):
            reset_config()
            with self.assertRaises(PermissionError):
                export.export_gerbers()

    def test_gerbers_call_drill_too(self):
        with mock.patch.object(export, "run_kicad_cli", side_effect=self._fake_cli()) as m:
            res = export.export_gerbers(layers="F.Cu,B.Cu")
        cmds = [c[0][0][:3] for c in m.call_args_list]
        self.assertEqual(cmds, [["pcb", "export", "gerbers"], ["pcb", "export", "drill"]])
        self.assertTrue(res["output_dir"].endswith("gerbers"))

    def test_missing_cli_message(self):
        from kcaa.utils import kicad_cli
        self.cfg.stop()
        with mock.patch.object(kicad_cli, "get_config") as cfg:
            cfg.return_value.kicad_cli = None
            with self.assertRaises(kicad_cli.KiCadCliNotFound):
                kicad_cli.run_kicad_cli(["version"])
            with self.assertRaises(kicad_cli.KiCadCliNotFound):
                export.run_drc()
        self.cfg.start()


from kcaa.config import find_kicad_cli  # noqa: E402


@unittest.skipUnless(find_kicad_cli(), "kicad-cli not installed")
class RealKiCadCliTests(unittest.TestCase):
    """Runs the installed kicad-cli against the fixture board."""

    def setUp(self):
        reset_config()
        context.set_project(copy_buck_project())

    def tearDown(self):
        context.clear_project()
        reset_config()

    def test_gerbers_and_drill(self):
        res = export.export_gerbers()
        self.assertTrue(res["gerbers"]["ok"], res["gerbers"]["stderr"])
        self.assertTrue(res["drill"]["ok"], res["drill"]["stderr"])
        exts = {f.rsplit(".", 1)[-1] for f in res["files"]}
        self.assertTrue({"gtl", "gbl", "gm1", "drl"} <= exts, res["files"])

    def _need_8(self):
        from kcaa.utils.kicad_cli import cli_version
        if cli_version()[0] < 8:
            self.skipTest("needs kicad-cli 8+")

    def test_erc_and_drc_run(self):
        self._need_8()
        for fn in (export.run_erc, export.run_drc):
            with self.subTest(fn=fn.__name__):
                res = fn()
                self.assertTrue(res["ok"], res["stderr"])
                self.assertGreater(res["summary"]["total"], 0)  # the fixture has dangling labels/tracks

    def test_kicad_sees_all_parts(self):
        res = export.export_netlist()
        self.assertTrue(res["ok"], res["stderr"])
        text = open(res["file"]).read()
        self.assertEqual(text.count("(comp "), 7)

    def test_bom_csv_matches_generate_bom(self):
        self._need_8()
        import csv
        res = export.export_bom_csv()
        self.assertTrue(res["ok"], res["stderr"])
        rows = list(csv.DictReader(open(res["file"])))
        got = sorted((r["Value"], r["Qty"]) for r in rows)
        want = sorted((l["value"], str(l["quantity"])) for l in schematic.generate_bom())
        self.assertEqual(got, want)

    def test_version_reported(self):
        self.assertRegex(project.get_project_info()["kicad_cli_version"], r"^\d+\.\d+")


if __name__ == "__main__":
    unittest.main()
