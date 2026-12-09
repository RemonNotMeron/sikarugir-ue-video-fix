# sikarugir-ue-video-fix

Reversible fix for Unreal Engine 4/5 **ElectraPlayer** black/green videos and softlocks in [Sikarugir](https://github.com/Sikarugir-App/Sikarugir) Wine wrappers on Apple Silicon Macs — without needing CrossOver or NotProton.

Tested in-game on **PUKEY GODDESS SHOT TRICK / Drunken Goddess Reflux** (`WS12WineSikarugir10.0_6`, DXMT) and verified at the binary level on `WS12WineSikarugir11.0_1`.

## How it works

On macOS Wine builds, Unreal Engine's ElectraPlayer queries `winegstreamer.dll` for `MF_SA_D3D_AWARE` and `MF_SA_D3D11_AWARE`. When those return `1`, Electra sends `MFT_MESSAGE_SET_D3D_MANAGER` and enters `winegstreamer`'s D3D sample-copier path, which leaves frames black/green, softlocks scenes, or crashes inside `ProcessOutput`.

This tool implements the same underlying fix as MacGameFix/NotProton's `40-unreal-video.conf` directly on a Sikarugir `.app` wrapper:

1. Parses the PE32+ headers and sections of `winegstreamer.dll` (both the engine builtin under `Contents/SharedSupport/wine/lib/wine/x86_64-windows/` and the prefix copy under `Contents/SharedSupport/prefix/drive_c/windows/system32/`).
2. Locates `MF_SA_D3D_AWARE` and `MF_SA_D3D11_AWARE` in `.rdata` and finds the unique `video_decoder_create_with_types` call pair in `.text` (ignoring `video_processor_create`, which sets the attributes in reverse order).
3. Changes both `SetUINT32` arguments from `1` to `0` (`movl $1, %r8d` → `movl $0, %r8d`).
4. If a binary ever contains CrossOver's `Skipping NV12 output format` macOS check, flips its branch (`75` → `eb`) automatically; skips cleanly on Sikarugir builds where `NV12` is already exposed.
5. Recomputes the PE Optional Header `CheckSum`, writes atomically, and preserves `.orig` backups for one-command revert.

Because it anchors on the Media Foundation GUIDs rather than fixed surrounding byte signatures, it works across both Wine 10 (`WS12WineSikarugir10.0_6`) and Wine 11 (`WS12WineSikarugir11.0_1`) instruction schedules.

## Requirements

- macOS with Python 3.10+ (stdlib only — no third-party packages)
- A Sikarugir `.app` wrapper (defaults to `~/Applications/Sikarugir/Steam.app`)

## Usage

**Quit Steam / any running Wine processes in the wrapper first.**

Check current status:

```bash
python3 sikarugir_ue_video_fix.py status
```

Preview without modifying files:

```bash
python3 sikarugir_ue_video_fix.py apply --dry-run
```

Apply the fix (creates `.orig` backups):

```bash
python3 sikarugir_ue_video_fix.py apply
```

Revert to the original `winegstreamer.dll`:

```bash
python3 sikarugir_ue_video_fix.py revert
```

To target a different wrapper bundle, pass its path as the last argument:

```bash
python3 sikarugir_ue_video_fix.py apply ~/Applications/Sikarugir/MyGame.app
```

## Caveats

- **Wrapper-wide while applied:** Wine loads `winegstreamer.dll` as a paired PE + Unix builtin (`winegstreamer.dll` + `winegstreamer.so`), so this applies to every game launched from the patched wrapper until you run `revert`. MacGameFix notes one title (*Town to City*) that crashes on menu video with `40-unreal-video.conf` enabled.
- **Re-apply after engine updates:** Updating the Sikarugir engine or wrapper overwrites `winegstreamer.dll`; run `status` / `apply` again afterward.
- **Game launch options:** For *PUKEY GODDESS SHOT TRICK* under DXMT, `-d3d11` in Steam launch options is sufficient.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Credits

- [MathiasKowoll/MacGameFix](https://github.com/MathiasKowoll/MacGameFix) (`40-unreal-video.conf`)
- [NotProtonNot/NotProton](https://github.com/NotProtonNot/NotProton)
- Steam (`4150720`) & Reddit (`r/DrunkenGoddessReflux`) community guides

## License

GNU General Public License v3.0 or later — see [LICENSE](LICENSE).
