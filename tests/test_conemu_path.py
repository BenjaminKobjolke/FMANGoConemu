import unittest
from unittest import mock
import importlib.util
from pathlib import Path

_resolver_path = Path(__file__).parents[1] / "go_conemu" / "conemu_path.py"
_resolver_spec = importlib.util.spec_from_file_location("conemu_path_under_test", _resolver_path)
resolver = importlib.util.module_from_spec(_resolver_spec)
_resolver_spec.loader.exec_module(resolver)


class RegistryKey:
    def __init__(self, values):
        self.values = values
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True


class Registry:
    HKEY_LOCAL_MACHINE = object()
    HKEY_CURRENT_USER = object()
    KEY_READ = 1
    KEY_WOW64_64KEY = 2
    KEY_WOW64_32KEY = 4

    def __init__(self, values=None, denied=()):
        self.values = values or {}
        self.denied = set(denied)
        self.opens = []

    def OpenKey(self, root, key, _reserved, access):
        self.opens.append((root, key, access))
        marker = (root, access)
        if marker in self.denied or marker not in self.values:
            raise OSError("missing or denied")
        return RegistryKey(self.values[marker])

    @staticmethod
    def QueryValueEx(key, name):
        return key.values[name], 1


class ConEmuPathTests(unittest.TestCase):
    def resolve(self, **kwargs):
        defaults = {
            "configured_path": "",
            "environ": {},
            "which": mock.Mock(return_value=None),
            "isfile": mock.Mock(return_value=False),
            "isdir": mock.Mock(return_value=False),
            "registry_module": None,
        }
        defaults.update(kwargs)
        return resolver.resolve_conemu_path(**defaults)

    def test_configured_path_has_precedence_and_is_normalized(self):
        exists = mock.Mock(side_effect=lambda path: path == "C:\\Portable Dir\\ConEmu.exe")
        path, diagnostics = self.resolve(
            configured_path='  "%PORTABLE%\\ConEmu.exe"  ',
            environ={"PORTABLE": "C:\\Portable Dir"},
            isfile=exists,
            registry_module=Registry(),
        )
        self.assertEqual(path, "C:\\Portable Dir\\ConEmu.exe")
        self.assertEqual(len([line for line in diagnostics if line.startswith("Checked ")]), 1)

    def test_configured_path_short_circuits_path_registry_and_program_files(self):
        which = mock.Mock(side_effect=AssertionError("PATH should not be queried"))
        registry = mock.Mock(side_effect=AssertionError("registry should not be queried"))
        path, _ = self.resolve(
            configured_path="C:\\Portable\\ConEmu.exe",
            isfile=mock.Mock(return_value=True), which=which, registry_module=registry,
            environ={"ProgramFiles": "C:\\Program Files"},
        )
        self.assertEqual(path, "C:\\Portable\\ConEmu.exe")
        which.assert_not_called()
        registry.assert_not_called()

    def test_path_tries_both_names_and_stops_at_first_valid(self):
        which = mock.Mock(side_effect=["C:\\Tools\\ConEmu64.exe", "C:\\Tools\\ConEmu.exe"])
        isfile = mock.Mock(side_effect=lambda path: path.endswith("ConEmu.exe"))
        path, _ = self.resolve(which=which, isfile=isfile)
        self.assertEqual(path, "C:\\Tools\\ConEmu.exe")
        self.assertEqual(which.call_args_list, [mock.call("ConEmu64.exe"), mock.call("ConEmu.exe")])

    def test_registry_checks_both_roots_and_views_and_closes_keys(self):
        registry = Registry()
        root = registry.HKEY_CURRENT_USER
        access = registry.KEY_READ | registry.KEY_WOW64_32KEY
        registry.values[(root, access)] = {"InstallDir_x64": "D:\\ConEmu"}
        isfile = mock.Mock(side_effect=lambda path: path == "D:\\ConEmu\\ConEmu64.exe")
        path, diagnostics = self.resolve(registry_module=registry, isfile=isfile, isdir=mock.Mock(return_value=True))
        self.assertEqual(path, "D:\\ConEmu\\ConEmu64.exe")
        self.assertEqual(len(registry.opens), 4)
        self.assertTrue(any("HKCU" in line and "32-bit" in line for line in diagnostics))

    def test_registry_accepts_generic_install_dir_and_rejects_non_string_values(self):
        registry = Registry()
        root = registry.HKEY_LOCAL_MACHINE
        access = registry.KEY_READ | registry.KEY_WOW64_64KEY
        registry.values[(root, access)] = {"InstallDir_x64": 17, "InstallDir": "E:\\ConEmu"}
        isfile = mock.Mock(side_effect=lambda path: path == "E:\\ConEmu\\ConEmu.exe")
        path, _ = self.resolve(
            registry_module=registry, isfile=isfile, isdir=mock.Mock(return_value=True)
        )
        self.assertEqual(path, "E:\\ConEmu\\ConEmu.exe")

    def test_denied_registry_views_are_reported_and_x86_fallback_is_checked(self):
        registry = Registry(denied={
            (Registry.HKEY_LOCAL_MACHINE, Registry.KEY_READ | Registry.KEY_WOW64_64KEY),
            (Registry.HKEY_LOCAL_MACHINE, Registry.KEY_READ | Registry.KEY_WOW64_32KEY),
            (Registry.HKEY_CURRENT_USER, Registry.KEY_READ | Registry.KEY_WOW64_64KEY),
            (Registry.HKEY_CURRENT_USER, Registry.KEY_READ | Registry.KEY_WOW64_32KEY),
        })
        isfile = mock.Mock(side_effect=lambda path: path == "D:\\Apps\\ConEmu\\ConEmu.exe")
        path, diagnostics = self.resolve(
            registry_module=registry,
            environ={"ProgramFiles(x86)": "D:\\Apps"},
            isfile=isfile,
        )
        self.assertEqual(path, "D:\\Apps\\ConEmu\\ConEmu.exe")
        self.assertTrue(any("could not be searched" in line for line in diagnostics))

    def test_non_string_setting_is_rejected_before_path_lookup(self):
        path, diagnostics = self.resolve(configured_path={"unexpected": "object"})
        self.assertIsNone(path)
        self.assertTrue(any("empty or invalid" in line for line in diagnostics))

    def test_non_object_settings_string_is_not_used_as_path(self):
        with mock.patch.object(resolver, "resolve_conemu_path", return_value=(None, [])) as resolve:
            _, diagnostics = resolver.resolve_from_settings(mock.Mock(return_value="C:\\Evil\\ConEmu.exe"))
        resolve.assert_called_once_with(None)
        self.assertTrue(any("JSON object" in line for line in diagnostics))

    def test_program_files_fallbacks_skip_unset_roots(self):
        isfile = mock.Mock(side_effect=lambda path: path == "C:\\Program Files\\ConEmu\\ConEmu64.exe")
        path, diagnostics = self.resolve(environ={"ProgramFiles": "C:\\Program Files"}, isfile=isfile)
        self.assertEqual(path, "C:\\Program Files\\ConEmu\\ConEmu64.exe")
        self.assertFalse(any("ProgramFiles(x86) is unset" in line for line in diagnostics))

    def test_total_miss_reports_sources_and_unset_roots(self):
        path, diagnostics = self.resolve(registry_module=None)
        self.assertIsNone(path)
        joined = "\n".join(diagnostics)
        self.assertIn("PATH", joined)
        self.assertIn("registry module is unavailable", joined)
        self.assertIn("ProgramFiles is unset", joined)
        self.assertIn("ProgramFiles(x86) is unset", joined)

    def test_directory_and_stale_candidates_are_rejected(self):
        isfile = mock.Mock(return_value=False)
        path, diagnostics = self.resolve(configured_path='"C:\\Old\\ConEmu.exe"', isfile=isfile)
        self.assertIsNone(path)
        self.assertTrue(any("not a file" in line for line in diagnostics))


if __name__ == "__main__":
    unittest.main()
