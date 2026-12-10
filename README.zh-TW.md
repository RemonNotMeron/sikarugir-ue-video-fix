# sikarugir-ue-video-fix

[![English](https://img.shields.io/badge/lang-English-lightgrey.svg)](README.md)
[![繁體中文](https://img.shields.io/badge/語言-繁體中文-blue.svg)](README.zh-TW.md)

針對 Apple Silicon Mac 上 [Sikarugir](https://github.com/Sikarugir-App/Sikarugir) Wine 容器的可還原修復工具，解決 Unreal Engine 4/5 **ElectraPlayer** 影片黑畫面／綠畫面與卡死問題——無需付費購買 CrossOver 或安裝 NotProton。

*免責聲明：此修復工具由 AI 協助製作，僅於下列[測試環境](#測試環境)驗證過功能，使用風險請自行承擔。*

## 解決的問題

在使用 **ElectraPlayer** 播放影片或動態背景的 Unreal Engine 4/5 遊戲中，macOS 的 Wine 容器常遇到以下狀況：

- 遊戲內過場影片與影片背景顯示為全黑（DXMT）或全綠（DXVK），有時還會缺少聲音。
- 等待影片播放的場景會卡死，或直接在 `winegstreamer` / `mfplat` 內閃退。
- 現有社群教學通常需要 CrossOver + NotProton + MacGameFix（`40-unreal-video.conf`）；本工具將底層相同的 `winegstreamer.dll` 修復直接套用到免費的 Sikarugir 容器上。

| 修復前                                | 修復後                              |
| ------------------------------------- | ----------------------------------- |
| ![修復前 1](docs/images/before-1.jpg) | ![修復後 1](docs/images/after-1.jpg) |
| ![修復前 2](docs/images/before-2.jpg) | ![修復後 2](docs/images/after-2.jpg) |
| ![修復前 3](docs/images/before-3.jpg) | ![修復後 3](docs/images/after-3.jpg) |
| ![修復前 4](docs/images/before-4.jpg) | ![修復後 4](docs/images/after-4.jpg) |

## 測試環境

- **macOS：** 15.8（build `24H23`），Apple Silicon（M4 Pro）
- **Sikarugir 容器版本：** `1.0.27`（Template `1.0.11`）
- **Wine 引擎：** `WS12WineSikarugir10.0_6`（`wine sikarugir 10.0 (revision 6)`）
- **繪圖後端：** DXMT（`v0.80-244-g7c8dee1`）
- **遊戲：** **PUKEY GODDESS SHOT TRICK**（Steam 啟動選項 `-d3d11`）

## 系統需求

- macOS 搭配 Python 3.10+（僅使用標準函式庫，無需任何第三方套件）
- 一個 Sikarugir `.app` 容器（通常位於 `~/Applications/Sikarugir/`）
  - 第一次使用 Sikarugir？請先參考 [Sikarugir Steam 安裝設定指南](docs/sikarugir-setup.zh-TW.md)。

## 使用方式

### 套用修復

> 還沒設定好 Sikarugir 與 Steam？請先參考 [Sikarugir Steam 安裝設定指南](docs/sikarugir-setup.zh-TW.md)。

1. **先完全關閉 Steam**（以及該容器內所有執行中的 Wine 處理程序）。
2. 下載 `sikarugir_ue_video_fix.py`：

```bash
curl -LO https://raw.githubusercontent.com/RemonNotMeron/sikarugir-ue-video-fix/main/sikarugir_ue_video_fix.py
```

3. 指定你的 Sikarugir `.app` 容器並執行 `apply`（小技巧：在終端機輸入 `python3 sikarugir_ue_video_fix.py apply ` 後，直接把 Finder 裡的 `.app` 拖進終端機視窗再按 Enter 即可）：

```bash
python3 sikarugir_ue_video_fix.py apply ~/Applications/Sikarugir/YourWrapper.app
```

> 若 `~/Applications/Sikarugir/` 內只有單一容器，可省略路徑直接執行 `python3 sikarugir_ue_video_fix.py apply`。若存在多個容器，腳本會列出清單供你複製貼上。

4. 重新開啟容器並啟動遊戲（*PUKEY GODDESS SHOT TRICK* 在 DXMT 下於 Steam 啟動選項填入 `-d3d11` 即可）。

### 其他指令（選用）

| 目的 | 指令 |
| --- | --- |
| 還原／恢復原始 `winegstreamer.dll` | `python3 sikarugir_ue_video_fix.py revert ~/Applications/Sikarugir/YourWrapper.app` |
| 檢查容器目前的修補狀態 | `python3 sikarugir_ue_video_fix.py status ~/Applications/Sikarugir/YourWrapper.app` |
| 預覽修改項目而不實際寫入檔案 | `python3 sikarugir_ue_video_fix.py apply --dry-run ~/Applications/Sikarugir/YourWrapper.app` |

## 注意事項

- **套用期間對整個容器生效：** Wine 會將 `winegstreamer.dll` 作為 PE + Unix 雙端內建模組（`winegstreamer.dll` + `winegstreamer.so`）載入，因此在執行 `revert` 還原之前，此修補會套用到該容器啟動的所有遊戲。MacGameFix 曾回報有一款遊戲（*Town to City*）在啟用 `40-unreal-video.conf` 後會於選單影片處閃退。
- **更新引擎後需重新套用：** 更新 Sikarugir 引擎或容器會覆寫 `winegstreamer.dll`，更新後請重新執行 `status` / `apply`。
- **遊戲啟動選項：** *PUKEY GODDESS SHOT TRICK* 在 DXMT 下，Steam 啟動選項僅需 `-d3d11`。

## 運作原理

在 macOS 的 Wine 建置版本中，Unreal Engine 的 ElectraPlayer 會向 `winegstreamer.dll` 查詢 `MF_SA_D3D_AWARE` 與 `MF_SA_D3D11_AWARE`。當兩者回傳 `1` 時，Electra 會送出 `MFT_MESSAGE_SET_D3D_MANAGER` 並進入 `winegstreamer` 的 D3D 影格複製路徑，導致畫面全黑／全綠、場景卡死，或在 `ProcessOutput` 內閃退。

本工具直接將 MacGameFix/NotProton `40-unreal-video.conf` 的核心修復套用到 Sikarugir `.app` 容器：

1. 解析 `winegstreamer.dll` 的 PE32+ 標頭與區段（同時處理 `Contents/SharedSupport/wine/lib/wine/x86_64-windows/` 下的引擎內建檔與 `Contents/SharedSupport/prefix/drive_c/windows/system32/` 下的容器複本）。
2. 在 `.rdata` 中定位 `MF_SA_D3D_AWARE` 與 `MF_SA_D3D11_AWARE`，並於 `.text` 中找出唯一的 `video_decoder_create_with_types` 呼叫配對（自動略過順序相反的 `video_processor_create`）。
3. 將兩處 `SetUINT32` 的參數由 `1` 改為 `0`（`movl $1, %r8d` → `movl $0, %r8d`）。
4. 若二進位檔含有 CrossOver 的 `Skipping NV12 output format` macOS 檢查，會自動翻轉其分支指令（`75` → `eb`）；在已預設開放 `NV12` 的 Sikarugir 版本上則會安全略過。
5. 重新計算 PE Optional Header 的 `CheckSum`，以原子寫入方式更新檔案，並保留 `.orig` 備份以便單一指令還原。

由於定位依據是 Media Foundation GUID 本身而非周邊固定位元組特徵，因此在 Wine 引擎重建後仍具備良好的相容性。

## 執行測試

```bash
python3 -m unittest discover -s tests -v
```

## 致謝

- [MathiasKowoll/MacGameFix](https://github.com/MathiasKowoll/MacGameFix)（`40-unreal-video.conf`）
- [NotProtonNot/NotProton](https://github.com/NotProtonNot/NotProton)
- Steam（`4150720`）與 Reddit（`r/DrunkenGoddessReflux`）社群指南

## 授權條款

採用 GNU General Public License v3.0 or later 授權 — 詳見 [LICENSE](LICENSE)。
