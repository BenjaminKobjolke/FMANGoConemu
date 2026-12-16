import importlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


class PaneCommand:
    pass


class GoConemuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fman = types.ModuleType("fman")
        cls.fman.DirectoryPaneCommand = PaneCommand
        cls.fman.show_alert = mock.Mock()
        cls.fman.load_json = mock.Mock(return_value={"conemu_path": "C:\\Custom\\ConEmu.exe"})
        url = types.ModuleType("fman.url")
        url.as_human_readable = lambda path: path
        url.as_url = lambda path: path
        cls.fman.url = url
        cls.modules_patch = mock.patch.dict(sys.modules, {"fman": cls.fman, "fman.url": url})
        cls.modules_patch.start()
        cls.plugin = importlib.import_module("go_conemu")
        cls.alt = importlib.import_module("go_conemu.command")
        cls.utils = importlib.import_module("go_conemu.utils")
        cls.logger = importlib.import_module("go_conemu.logger")
        cls.logger.ENABLE_LOGGING = False
        cls.plugin.ENABLE_LOGGING = False
        resolve_custom_path = lambda _load_json: (
            "C:\\Custom\\ConEmu.exe", ["configured executable"]
        )
        cls.plugin.resolve_from_settings = resolve_custom_path
        cls.alt.resolve_from_settings = resolve_custom_path

    @classmethod
    def tearDownClass(cls):
        for name in tuple(sys.modules):
            if name == "go_conemu" or name.startswith("go_conemu."):
                del sys.modules[name]
        cls.modules_patch.stop()

    def setUp(self):
        self.fman.load_json.reset_mock(return_value=True, side_effect=True)
        self.fman.load_json.return_value = {"conemu_path": "C:\\Custom\\ConEmu.exe"}
        self.fman.show_alert.reset_mock()

    def test_both_command_definitions_use_custom_executable_for_local_paths(self):
        for module in (self.plugin, self.alt):
            with self.subTest(module=module.__name__), mock.patch.object(module.subprocess, "call") as launch:
                command = module.GoConemu()
                command.pane = mock.Mock()
                command.pane.get_path.return_value = "C:\\Work Folder"
                command()
                self.assertEqual(launch.call_args.args[0], '"C:\\Custom\\ConEmu.exe" -Single -Dir "C:\\Work Folder"')

    def test_discovery_failure_alerts_once_before_pane_or_network_side_effects(self):
        for module in (self.plugin, self.alt):
            self.fman.show_alert.reset_mock()
            with self.subTest(module=module.__name__), \
                    mock.patch.object(module, "resolve_from_settings", return_value=(None, ["checked PATH"])), \
                    mock.patch.object(module.subprocess, "call") as launch, \
                    mock.patch.object(module.subprocess, "check_output") as net_use:
                command = module.GoConemu()
                command.pane = mock.Mock()
                command()
                command.pane.get_path.assert_not_called()
                launch.assert_not_called()
                net_use.assert_not_called()
                self.fman.show_alert.assert_called_once()
                alert = self.fman.show_alert.call_args.args[0]
                self.assertIn("conemu_path", alert)
                self.assertIn("Settings\\ConEmu Settings.json", alert)

    def test_settings_loader_uses_named_defaults_file(self):
        self.fman.load_json.return_value = {}
        self.plugin.conemu_path.resolve_from_settings(self.fman.load_json)
        self.fman.load_json.assert_called_with("ConEmu Settings.json", default={})
        defaults = Path(__file__).parents[1] / "ConEmu Settings.json"
        self.assertEqual(json.loads(defaults.read_text()), {"conemu_path": ""})

    def test_exported_command_preserves_existing_and_new_unc_mapping_behavior(self):
        unc = "\\\\server\\share\\folder"
        with mock.patch.object(self.plugin.subprocess, "check_output", return_value=b"V: \\\\server\\share"), \
                mock.patch.object(self.plugin.subprocess, "call") as launch:
            command = self.plugin.GoConemu()
            command.pane = mock.Mock()
            command.pane.get_path.return_value = unc
            command()
            command.pane.set_path.assert_called_once_with("V:\\folder")
            self.assertIn('"C:\\Custom\\ConEmu.exe" -Single -Dir "V:\\folder"', launch.call_args.args[0])

        with mock.patch.object(self.plugin.subprocess, "check_output", return_value=b""), \
                mock.patch.object(self.plugin, "get_free_drive_letters", return_value=["Z:"]), \
                mock.patch.object(self.plugin, "create_network_mapping", return_value=0) as map_drive, \
                mock.patch.object(self.plugin.subprocess, "call") as launch:
            command = self.plugin.GoConemu()
            command.pane = mock.Mock()
            command.pane.get_path.return_value = unc
            command()
            map_drive.assert_called_once_with("Z:", "\\\\server\\share")
            command.pane.set_path.assert_called_once_with("Z:\\folder")
            self.assertIn('"C:\\Custom\\ConEmu.exe" -Single -Dir "Z:\\folder"', launch.call_args.args[0])

    def test_exported_command_fallbacks_keep_resolved_executable(self):
        unc = "\\\\server\\share\\folder"
        cases = ((["Z:"], 1, None), ([], None, None), (None, None, OSError("offline")))
        for free_drives, mapping_result, output_error in cases:
            with self.subTest(free_drives=free_drives, output_error=output_error), \
                    mock.patch.object(self.plugin.subprocess, "check_output", side_effect=output_error or [b""]), \
                    mock.patch.object(self.plugin, "get_free_drive_letters", return_value=free_drives or []), \
                    mock.patch.object(self.plugin, "create_network_mapping", return_value=mapping_result or 0), \
                    mock.patch.object(self.plugin.subprocess, "call") as launch:
                command = self.plugin.GoConemu()
                command.pane = mock.Mock()
                command.pane.get_path.return_value = unc
                command()
                self.assertTrue(launch.call_args.args[0].startswith('"C:\\Custom\\ConEmu.exe"'))

    def test_unparseable_network_path_forwards_executable_to_batch_helper(self):
        with mock.patch.object(self.plugin.subprocess, "check_output", return_value=b""), \
                mock.patch.object(self.plugin, "create_batch_file", return_value="launcher.bat") as batch, \
                mock.patch.object(self.plugin.os, "startfile", create=True) as start:
            command = self.plugin.GoConemu()
            command.pane = mock.Mock()
            command.pane.get_path.return_value = "\\\\server"
            command()
            self.assertEqual(batch.call_args.args[1], "C:\\Custom\\ConEmu.exe")
            start.assert_called_once_with("launcher.bat")

    def test_both_batch_helpers_write_the_supplied_quoted_executable(self):
        with tempfile.TemporaryDirectory() as temp_dir, mock.patch.dict(os.environ, {"TEMP": temp_dir}):
            for helper in (self.plugin.create_batch_file, self.utils.create_batch_file):
                output = helper("\\\\server\\share", "D:\\Custom Dir\\ConEmu.exe", "test.log")
                content = Path(output).read_text()
                self.assertIn('"D:\\Custom Dir\\ConEmu.exe" -Single -Dir "%CD%"', content)


if __name__ == "__main__":
    unittest.main()
