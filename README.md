# sikarugir-ue-video-fix

[![English](https://img.shields.io/badge/lang-English-blue.svg)](README.md)
[![繁體中文](https://img.shields.io/badge/語言-繁體中文-lightgrey.svg)](README.zh-TW.md)

Reversible fix for Unreal Engine 4/5 **ElectraPlayer** black/green videos and softlocks in [Sikarugir](https://github.com/Sikarugir-App/Sikarugir) Wine wrappers on Apple Silicon Macs — without needing CrossOver or NotProton. 

*Disclaimer: This fix is made with AI, and tested only for functionality under [listed environment](#tested-environment) , so use at your own risk.*

## What problem it solves

In Unreal Engine 4/5 games that play video or animated backgrounds through **ElectraPlayer**, macOS Wine wrappers commonly hit one of these failures:

- In-game videos and video-based backgrounds render as solid black (DXMT) or solid green (DXVK), sometimes with missing audio.
- Scenes waiting on video playback softlock or crash inside `winegstreamer` / `mfplat`.
- Existing community guides rely on CrossOver + NotProton + MacGameFix (`40-unreal-video.conf`); this tool applies the same underlying `winegstreamer.dll` fix directly to a free Sikarugir wrapper.

| Before                                | After                               |
| ------------------------------------- | ----------------------------------- |
| ![Before 1](docs/images/before-1.jpg) | ![After 1](docs/images/after-1.jpg) |
| ![Before 2](docs/images/before-2.jpg) | ![After 2](docs/images/after-2.jpg) |
| ![Before 3](docs/images/before-3.jpg) | ![After 3](docs/images/after-3.jpg) |
| ![Before 4](docs/images/before-4.jpg) | ![After 4](docs/images/after-4.jpg) |

## Tested environment

- **macOS:** 15.8 (build `24H23`), Apple Silicon (M4 Pro)
- **Sikarugir Wrapper:** `1.0.27` (Template `1.0.11`)
- **Wine Engine:** `WS12WineSikarugir10.0_6` (`wine sikarugir 10.0 (revision 6)`)
- **Renderer:** DXMT (`v0.80-244-g7c8dee1`)
- **Game:** **PUKEY GODDESS SHOT TRICK** (Steam launch option `-d3d11`)

## Requirements

- macOS with Python 3.10+ (stdlib only — no third-party packages)
- A Sikarugir `.app` wrapper (typically inside `~/Applications/Sikarugir/`)
  - New to Sikarugir? Follow the [Sikarugir Steam Setup Guide](docs/sikarugir-setup.md) first.

## Usage

### Apply the fix

> Haven't set up Sikarugir + Steam yet? Follow the [Sikarugir Steam Setup Guide](docs/sikarugir-setup.md) first.

1. **Quit Steam** (and any running Wine processes in the wrapper).
2. Download `sikarugir_ue_video_fix.py`:

```bash
curl -LO https://raw.githubusercontent.com/RemonNotMeron/sikarugir-ue-video-fix/main/sikarugir_ue_video_fix.py
```

3. Run `apply` with your Sikarugir `.app` wrapper (tip: type `python3 sikarugir_ue_video_fix.py apply `, then drag your `.app` from Finder into Terminal and press Enter):

```bash
python3 sikarugir_ue_video_fix.py apply ~/Applications/Sikarugir/YourWrapper.app
```

> If `~/Applications/Sikarugir/` only contains a single wrapper, you can omit the path and run `python3 sikarugir_ue_video_fix.py apply`. If multiple wrappers exist, the script lists them so you can copy the one you want.

4. Reopen your wrapper and launch the game (for *PUKEY GODDESS SHOT TRICK* under DXMT, set Steam launch option `-d3d11`).

### Other commands (optional)

| Goal                                        | Command                                                                                      |
| ------------------------------------------- | -------------------------------------------------------------------------------------------- |
| Undo / restore original `winegstreamer.dll` | `python3 sikarugir_ue_video_fix.py revert ~/Applications/Sikarugir/YourWrapper.app`          |
| Check whether a wrapper is patched          | `python3 sikarugir_ue_video_fix.py status ~/Applications/Sikarugir/YourWrapper.app`          |
| Preview changes without modifying files     | `python3 sikarugir_ue_video_fix.py apply --dry-run ~/Applications/Sikarugir/YourWrapper.app` |

## Caveats

- **Wrapper-wide while applied:** Wine loads `winegstreamer.dll` as a paired PE + Unix builtin (`winegstreamer.dll` + `winegstreamer.so`), so this applies to every game launched from the patched wrapper until you run `revert`. MacGameFix notes one title (*Town to City*) that crashes on menu video with `40-unreal-video.conf` enabled.
- **Re-apply after engine updates:** Updating the Sikarugir engine or wrapper overwrites `winegstreamer.dll`; run `status` / `apply` again afterward.
- **Game launch options:** For *PUKEY GODDESS SHOT TRICK* under DXMT, `-d3d11` in Steam launch options is sufficient.

## How it works

On macOS Wine builds, Unreal Engine's ElectraPlayer queries `winegstreamer.dll` for `MF_SA_D3D_AWARE` and `MF_SA_D3D11_AWARE`. When those return `1`, Electra sends `MFT_MESSAGE_SET_D3D_MANAGER` and enters `winegstreamer`'s D3D sample-copier path, which leaves frames black/green, softlocks scenes, or crashes inside `ProcessOutput`.

This tool implements the same underlying fix as MacGameFix/NotProton's `40-unreal-video.conf` directly on a Sikarugir `.app` wrapper:

1. Parses the PE32+ headers and sections of `winegstreamer.dll` (both the engine builtin under `Contents/SharedSupport/wine/lib/wine/x86_64-windows/` and the prefix copy under `Contents/SharedSupport/prefix/drive_c/windows/system32/`).
2. Locates `MF_SA_D3D_AWARE` and `MF_SA_D3D11_AWARE` in `.rdata` and finds the unique `video_decoder_create_with_types` call pair in `.text` (ignoring `video_processor_create`, which sets the attributes in reverse order).
3. Changes both `SetUINT32` arguments from `1` to `0` (`movl $1, %r8d` → `movl $0, %r8d`).
4. If a binary ever contains CrossOver's `Skipping NV12 output format` macOS check, flips its branch (`75` → `eb`) automatically; skips cleanly on Sikarugir builds where `NV12` is already exposed.
5. Recomputes the PE Optional Header `CheckSum`, writes atomically, and preserves `.orig` backups for one-command revert.

Because it anchors on the Media Foundation GUIDs rather than fixed surrounding byte signatures, it stays resilient across Wine engine rebuilds.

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
