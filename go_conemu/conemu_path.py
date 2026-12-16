"""Locate a usable ConEmu executable without assuming an install location."""

import os
import shutil


_REGISTRY_DEFAULT = object()
SETTINGS_FILE = "ConEmu Settings.json"


def _normalize_path(value, environ):
    if not isinstance(value, str):
        return None
    value = value.strip().strip('"').strip()
    if not value:
        return None
    # Expand variables with the current environment, including Windows %NAME% syntax.
    for name, replacement in environ.items():
        value = value.replace("%{}%".format(name), replacement)
    value = os.path.expandvars(value)
    value = os.path.expanduser(value)
    return value


def resolve_conemu_path(configured_path=None, environ=None, which=None, isfile=None,
                        isdir=None, registry_module=_REGISTRY_DEFAULT):
    """Return ``(executable, diagnostics)`` using the documented discovery order.

    ``None`` means no candidate was found. Discovery is deliberately uncached so each
    command invocation sees current settings, PATH, registry, and filesystem state.
    Optional dependencies make the resolver deterministic in unit tests.
    """
    environ = os.environ if environ is None else environ
    which = shutil.which if which is None else which
    isfile = os.path.isfile if isfile is None else isfile
    isdir = os.path.isdir if isdir is None else isdir
    diagnostics = []

    def candidate(value, source):
        path = _normalize_path(value, environ)
        if path is None:
            diagnostics.append("{}: no usable path was supplied".format(source))
            return None
        try:
            if isfile(path):
                diagnostics.append("Checked {}: found {}".format(source, path))
                return path
        except (OSError, ValueError, TypeError) as error:
            diagnostics.append("Checked {}: could not inspect {} ({})".format(source, path, error))
            return None
        diagnostics.append("Checked {}: {} is not a file".format(source, path))
        return None

    if isinstance(configured_path, str) and configured_path.strip().strip('"').strip():
        found = candidate(configured_path, "setting conemu_path")
        if found:
            return found, diagnostics
    else:
        diagnostics.append("Setting conemu_path: empty or invalid; continuing discovery")

    for executable in ("ConEmu64.exe", "ConEmu.exe"):
        try:
            located = which(executable)
        except (OSError, ValueError) as error:
            diagnostics.append("PATH lookup for {} failed ({})".format(executable, error))
            continue
        if located:
            found = candidate(located, "PATH ({})".format(executable))
            if found:
                return found, diagnostics
        else:
            diagnostics.append("PATH: {} was not found".format(executable))

    if registry_module is _REGISTRY_DEFAULT:
        try:
            import winreg as registry_module
        except ImportError:
            registry_module = None
    if registry_module is None:
        diagnostics.append("Registry: registry module is unavailable")
    else:
        roots = (
            (registry_module.HKEY_LOCAL_MACHINE, "HKLM"),
            (registry_module.HKEY_CURRENT_USER, "HKCU"),
        )
        views = (
            (getattr(registry_module, "KEY_WOW64_64KEY", 0), "64-bit"),
            (getattr(registry_module, "KEY_WOW64_32KEY", 0), "32-bit"),
        )
        value_names = ("InstallDir_x64", "InstallDir", "InstallDir_x86")
        key_path = r"Software\ConEmu"
        for root, root_name in roots:
            for view_flag, view_name in views:
                access = getattr(registry_module, "KEY_READ", 0) | view_flag
                source = "{} {} registry view".format(root_name, view_name)
                try:
                    with registry_module.OpenKey(root, key_path, 0, access) as key:
                        diagnostics.append("Searched {} ({})".format(source, key_path))
                        for value_name in value_names:
                            try:
                                value, _kind = registry_module.QueryValueEx(key, value_name)
                            except (OSError, ValueError, TypeError):
                                continue
                            directory = _normalize_path(value, environ)
                            if directory is None:
                                diagnostics.append("{}: {} is not a usable directory".format(source, value_name))
                                continue
                            try:
                                if not isdir(directory):
                                    diagnostics.append("{}: {} is not a directory".format(source, directory))
                                    continue
                            except (OSError, ValueError, TypeError) as error:
                                diagnostics.append("{}: could not inspect {} ({})".format(source, directory, error))
                                continue
                            for name in ("ConEmu64.exe", "ConEmu.exe"):
                                found = candidate(os.path.join(directory, name), "{} {}".format(source, value_name))
                                if found:
                                    return found, diagnostics
                except (OSError, ValueError, TypeError) as error:
                    diagnostics.append("{} could not be searched ({})".format(source, error))

    program_files = environ.get("ProgramFiles")
    if program_files:
        found = candidate(os.path.join(program_files, "ConEmu", "ConEmu64.exe"), "ProgramFiles fallback")
        if found:
            return found, diagnostics
    else:
        diagnostics.append("ProgramFiles is unset; skipped its ConEmu fallback")

    program_files_x86 = environ.get("ProgramFiles(x86)")
    if program_files_x86:
        found = candidate(os.path.join(program_files_x86, "ConEmu", "ConEmu.exe"), "ProgramFiles(x86) fallback")
        if found:
            return found, diagnostics
    else:
        diagnostics.append("ProgramFiles(x86) is unset; skipped its ConEmu fallback")

    return None, diagnostics


def resolve_from_settings(load_json):
    """Load fman's merged settings and resolve the configured or discovered path."""
    settings_diagnostics = []
    try:
        settings = load_json(SETTINGS_FILE, default={})
    except Exception as error:
        settings = None
        settings_diagnostics.append(
            "Settings could not be loaded ({}); continuing automatic discovery".format(type(error).__name__)
        )

    if isinstance(settings, dict):
        configured_path = settings.get("conemu_path")
    else:
        configured_path = None
        settings_diagnostics.append("Settings must be a JSON object; treating conemu_path as invalid")

    path, diagnostics = resolve_conemu_path(configured_path)
    return path, settings_diagnostics + diagnostics


def discovery_alert(diagnostics):
    """Build the actionable message shown when no ConEmu executable was found."""
    checked = "\n".join("• {}".format(item) for item in diagnostics)
    return (
        "ConEmu could not be found. Checked locations and sources:\n{}\n\n"
        "Set conemu_path to the full executable path in "
        "%APPDATA%\\fman\\Plugins\\User\\Settings\\ConEmu Settings.json, "
        "then restart fman."
    ).format(checked)
