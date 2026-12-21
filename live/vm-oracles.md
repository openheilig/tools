# Windows reference runs in a VM

**Status:** Reference procedure recorded 2026-12-04 for the guest below.
**Purpose:** Run your own Windows Sacred Gold install, or the 2001 Armalion
prerelease, as a reference in a local virtual machine.

These are original Windows programs, not tests of the Godot port on Windows.
They do not replace the [Linux capture runner](../drive/README.md#native-001-observation)
or qualify its build-specific observations. Neither run is a distributable
package or a pixel-parity oracle. Use your own
licensed install and keep the guest, its captures and its logs private. The
procedures were verified on a Windows Server 2025 libvirt guest with QXL video
and a 1024×768 RDP desktop. Substitute your own VM name, address, account and
install paths. Never put the guest password in a script or document; pass it
through standard input from your own secret store.

## Shared setup

The recorded commands assume an isolated test host and disposable guest.
`-ac` disables X access control, `/cert:ignore` skips certificate checks and
the `icacls` examples grant Modify to the guest's Users group, not only the
interactive account. Do not copy those settings to a shared system.

- **Video:** QXL. Standard VGA did not work.
- **Renderer wrapper:** dgVoodoo2 2.87.3 (MS/x86 build). Output
  `bestavailable`, fullscreen, unforced resolution, watermark disabled.
- **No compatibility layers:** no XP/Win98 mode and no `-w`/`-h` arguments.
- **Interactive session:** WinRM runs in session 0, which cannot host a
  fullscreen DirectDraw game. Start the game through a scheduled task with an
  interactive principal.
- **Capture through RDP:** `virsh screenshot` reads the QXL console back as a
  flat black frame while the game is rendering. Capture from a headless RDP
  client instead:

```sh
Xvfb :99 -screen 0 1024x768x24 -ac +extension XTEST
printf '%s\n' "$PASSWORD" | DISPLAY=:99 xfreerdp3 /v:"$VM_ADDRESS" \
  /u:"$VM_USER" /from-stdin /cert:ignore /size:1024x768 \
  /scale-desktop:100 /gfx:AVC444:off
DISPLAY=:99 import -window root shot.png
```

Keep one RDP session. A visible client can displace the headless one, and the
interactive task follows whichever session holds the console. Connect RDP
before starting the task. Host XTEST input (`xdotool`) works with no visible
client attached; with one attached, Windows-native `user32` input is more
reliable.

- **Check every frame:** a reattached RDP framebuffer can stay black while the
  game runs, and a crashed game leaves the desktop visible. Check that the
  process is alive and count distinct colours before reading a capture.

## Windows Sacred Gold

**Writable world files are required.** Sacred maps `WORLD\SECTORS.WLDX` and
`WORLD\SECTORS.KEYX` read/write. Files copied from read-only media keep the
ReadOnly attribute; the mapping then fails and the game crashes during
Start Game with misleading low-address access violations. Clear the attribute
and grant the interactive user Modify access:

```powershell
foreach ($p in @("$Install\WORLD\SECTORS.WLDX", "$Install\WORLD\SECTORS.KEYX")) {
  (Get-Item $p).IsReadOnly = $false
  icacls $p /grant '*S-1-5-32-545:(M)'
}
```

Copy dgVoodoo2's `DDraw.dll`, `D3DImm.dll`, `D3D8.dll` and `D3D9.dll` next to
`Sacred.exe` and launch `Sacred.exe nomovie` from the install directory. The
verified untouched executable had SHA-256
`DB9B86A44C8C1CC8C5ED9E3F427121AB8B4ED62760861E58995F10AF9D971E74`.

Menu coordinates in the 1024×768 surface:

| Control | Point |
|---|---|
| Ancaria Campaign | 500, 286 |
| Seraphim | 213, 350 |
| Start Game | 610, 714 |

**Acceptance:** the Seraphim start scene is visible, the game still responds
after 30 seconds, and the Windows Application log has no new crash event.
Stop the process, unregister the task and disconnect RDP when finished.

## Armalion prerelease, 2001-09-20

Armalion v0.22ß ships its own `PAK/` and `World/` data, a year before release.
It can't arbitrate a parity difference, but its `DEBUG.LOG` and console
expose engine behaviour that retail hides.

1. Package the build directory as an ISO and attach it to the guest:

   ```sh
   xorriso -as mkisofs -V ARMALION2001 -J -joliet-long -r \
     -o armalion-2001-09-20.iso "$ARMALION_BUILD"
   virsh change-media "$VM" sdb "$PWD/armalion-2001-09-20.iso" --insert --live
   ```

2. Copy it to a writable guest disk and clear ReadOnly. The engine writes
   `DEBUG.LOG` and `memleaks.log` next to itself; rename the shipped copies
   first, because the first run overwrites them.

   ```powershell
   robocopy D:\ $Armalion /E /XF *.i64 /NFL /NDL /NJH
   Get-ChildItem $Armalion -Recurse -File | ForEach-Object { $_.IsReadOnly = $false }
   icacls $Armalion /grant "*S-1-5-32-545:(OI)(CI)(M)" /T /C /Q
   ```

3. Copy only dgVoodoo2's `DDraw.dll` and `D3DImm.dll` (with its config) next
   to the executable. Armalion imports DirectDraw only and gets Direct3D 7
   through `QueryInterface`.
4. Rename the `.bik` files under `Movie\` in the disposable copy.
   Missing movies are logged and skipped. The startup code also tests
   `nomovie`, but these runs did not test that argument.
5. Launch **`armalion_us.exe`**. Its compile stamp matches the shipped
   `DEBUG.LOG`, and it carries more debug strings than `armalion.exe`. The game
   sets a 1024×768 mode, the same size as retail captures.

Main menu: NEW CAMPAIGN (520, 192) and QUIT (510, 482) were verified; the other
bars sit on a 58-pixel pitch below NEW CAMPAIGN. NEW CAMPAIGN enters the world
directly. `Escape` returns to the menu. Read `DEBUG.LOG` as cp1252.

### Hazards

- **SCENARIO crashes the build** (`0xc0000005` in `ntdll.dll`). Don't click it.
- **Typing `cheat` in the console kills the process** through a debug assert,
  with no crash event logged.
- **Screen-edge mouse pans the camera** and does not recentre; click near the
  hero to walk.
- **Ordinary walking writes nothing to `DEBUG.LOG`.** The log covers boot,
  world load, menu and teardown, plus the console commands below.

### Console

Press `` ` `` (backtick) once to open the console. It isn't a toggle. It draws
as a thin translucent strip at the bottom of the screen inside the HUD layer,
so press backslash to show the HUD if you hid it. It has its own command set,
not the script API; use the parenthesised form, because `teleport 8` is
accepted and ignored.

| Command | Effect |
|---|---|
| `teleport(n)` | Moves the hero to one of ten fixed patch-coordinate destinations. `teleport(8)` is a farm in a populated soldier area. |
| `create(TYPE, x, y, 0)` | Spawns a type at patch coordinates. |
| `createfx(TYPE, x, y)` | Spawns a type, including creatures, at world coordinates. Don't quote the type name. |
| `setactivecreature(1)` | Selects the hero, object reference 1. Required before level commands. |
| `setherolvl(n)` | Sets the selected creature's level, clamped to 0–255; silently ignored without an active creature. |
| `heal`, `stats` | Restores the hero and prints `HP:%i/%i CD:%i/%i MA:%i/%i`. |

Spawning `TYPE_NPC_MINOTAUR` on the hero with both `create` and `createfx`
puts the patch-to-world scale at about 53.67 units per patch. Attacking it
fires `cCreature::receive_event(DAMAGE)` traces with `Ref`, `ALVL`, `DLVL`,
`AT`, `PA` and the hit percentage. The hero starts at level 4.
`cCreature::canWalk()` has not been observed to fire.

When finished, QUIT from the menu, unregister the task, disconnect RDP, stop
Xvfb and eject the ISO.

## Armalion build differences under Wine

The original September US and December 11 programs also reached play under
Wine 11.23 with their own data. A 1024×768 Xvfb screen did not guarantee
a 1024×768×16 DirectDraw mode. Disabling RANDR exposed the mode but the
exclusive switch still failed. A private 1024×768 Wine virtual desktop
with RANDR disabled passed the switch, Direct3D 7 device creation and page
flip. Check all three before spending an observation on the game.

**December's sixth menu entry is Load, not Quit.** New Campaign opens
character creation. Escape there closed the application. Escape during play
opened a Sound / Options / Quit overlay over the world. **Beenden** there
returns to the main menu. Wait for that screen, then choose its seventh
entry, **Beenden**, to exit the program. Require exit 0 and both
`Armalion Terminated` and `log closed` in the application log. The overlay
alone does not establish a simulation pause. Never replay September menu
coordinates against another screen or build.
