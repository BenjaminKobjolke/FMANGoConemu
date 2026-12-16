# GoConemu

_This is a Windows plugin for [fman](https://fman.io/), a dual pane file manager. It provides commands for working with
[Conemu](https://conemu.github.io/), a better Windows terminal, and network paths._

## Commands

### GoConemu

Press ALT+SHIFT+C to open the current directory in a new Conemu window.

### MapNetworkDrive

Use the Command Palette to run the "map_network_drive" command. This command:

1. Maps the current network path to a drive letter (using an existing mapping or creating a new one)
2. Navigates to the mapped path in fman

### Network Path Handling

When using the plugin with network paths (e.g., `\\SERVER\Share\Folder`), the plugin will:

1. Check if the network path is already mapped to a drive letter using `net use`
2. If a mapping exists:
   - Extract the drive letter (e.g., V:)
   - Construct a new path using the drive letter and the remaining path
   - Update the active pane in fman to the new path
   - Launch ConEmu with this new path
3. If no mapping exists:
   - Find a free drive letter starting from Z and counting backwards
   - Use `net use` to create a new network mapping
   - Update the active pane in fman to the new path
   - Launch ConEmu with the new mapped path

This improves compatibility with applications that don't handle UNC paths well and ensures proper handling of paths with spaces or special characters. Additionally, it keeps both fman and ConEmu in sync by updating the active pane in fman to the new drive letter path.

## Notes

### Select terminal (F9)

With an fman++ build that includes plugin terminal presets from [#20449](https://github.com/BenjaminKobjolke/fman-plus-plus), restart fman, open **Command Palette > Select terminal**, and choose **ConEmu**. Press **F9** in the pane whose folder you want to open.

This preset is listed only when `C:\Program Files\ConEmu\ConEmu64.exe` exists. It uses that fixed path and does not inherit `ConEmu Settings.json`, PATH or registry discovery, or GoConemu's network-drive mapping. Custom or portable installations can continue using **GoConemu** with **ALT+SHIFT+C**; changing `conemu_path` alone does not change this preset.

### Choosing a ConEmu installation

The plugin discovers ConEmu when you press **ALT+SHIFT+C**. To select a specific installation,
set `conemu_path` to the full path of its executable (not a folder or a command with arguments):

```json
{
  "conemu_path": "D:\\Tools\\ConEmu\\ConEmu64.exe"
}
```

The plugin's default `ConEmu Settings.json` leaves this setting empty. An empty or invalid path
falls back to automatic discovery. Discovery checks, in order:

1. The configured `conemu_path` executable.
2. `ConEmu64.exe`, then `ConEmu.exe` on `PATH`.
3. `Software\\ConEmu` in `HKEY_LOCAL_MACHINE`, then `HKEY_CURRENT_USER`, in both 64-bit and
   32-bit registry views. It checks the `InstallDir_x64`, `InstallDir`, and `InstallDir_x86`
   directory values for `ConEmu64.exe`, then `ConEmu.exe`.
4. `%ProgramFiles%\\ConEmu\\ConEmu64.exe`, then
   `%ProgramFiles(x86)%\\ConEmu\\ConEmu.exe`.

Portable, Scoop, and custom installations can be selected by setting `conemu_path`; they can also
be found through `PATH` when their executable is available there. If no executable is found, the
plugin shows the sources and locations it checked and explains how to set the path.

To override the plugin default, open **Command Palette > Open data directory**, then create or
edit `fman\\Plugins\\User\\Settings\\ConEmu Settings.json` beneath that directory. Restart
fman after editing because settings are cached for the current session.

Local folders open directly in ConEmu. For network folders, the plugin keeps the behavior above:
it uses an existing drive mapping, or tries to map a free drive letter and opens that mapped path.
If the path cannot be parsed, it uses a batch file with `pushd` to open the UNC location.

## Contributors

- [thesonofugly](https://github.com/thesonofugly)
