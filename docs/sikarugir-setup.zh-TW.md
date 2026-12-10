# Sikarugir 與 Steam 安裝設定指南（macOS）

[![English](https://img.shields.io/badge/lang-English-lightgrey.svg)](sikarugir-setup.md)
[![繁體中文](https://img.shields.io/badge/語言-繁體中文-blue.svg)](sikarugir-setup.zh-TW.md)

一步步教你安裝 [Sikarugir](https://github.com/Sikarugir-App/Sikarugir)、建立內含 Steam 的 Wine 容器，並準備好套用 [sikarugir-ue-video-fix](../README.zh-TW.md)。

---

## 1. 安裝 Sikarugir

> [!CAUTION]
> 請務必從官方儲存庫 [Sikarugir-App/Sikarugir](https://github.com/Sikarugir-App/Sikarugir) 安裝。正如 Sikarugir 團隊所警告，`sikarugir.com` **並非**官方網站，與該專案毫無關聯。

**系統需求：** macOS 14.6 或更新版本，以及 [Homebrew](https://brew.sh/)。

1. 若你使用的是 Apple Silicon Mac（M1–M4），請先安裝 **Rosetta 2**：

```bash
/usr/sbin/softwareupdate --install-rosetta --agree-to-license
```

2. 透過 Homebrew 安裝 Sikarugir：

```bash
brew upgrade
brew trust Sikarugir-App/sikarugir
brew install --cask Sikarugir-App/sikarugir/sikarugir
```

3. 從「應用程式」資料夾（或 Spotlight）開啟 **Sikarugir Creator**。

---

## 2. 建立 Steam 容器

1. **Template** 保持預設不動，引擎（Engine）選擇 **`WS12WineSikarugir10.0_6`**，然後點擊 **Create**。

![選擇引擎 WS12WineSikarugir10.0_6 並點擊 Create](images/sikarugir-guide/step-01.png)

2. 將容器命名為 `Steam.app`（或任何你喜歡的名稱）並點擊 **Save**。

![將容器命名為 Steam.app 並點擊 Save](images/sikarugir-guide/step-02.png)

3. 點擊 **Show It** 在 Finder 中顯示該容器（預設位於 `~/Applications/Sikarugir/`）。

![點擊 Show It 在 Finder 中開啟容器位置](images/sikarugir-guide/step-03.png)

4. 在 `Steam.app` 上按右鍵，選擇 **顯示套件內容（Show Package Contents）**。

![在容器上按右鍵並選擇顯示套件內容](images/sikarugir-guide/step-04.png)

5. 開啟 `Contents` 資料夾，雙擊開啟 **`Configure.app`**。

![雙擊開啟 Contents 內的 Configure.app](images/sikarugir-guide/step-05.png)

---

## 3. 透過 Winetricks 安裝 Steam 與中文字型

6. 點擊 Configure 視窗下方中間的 **Winetricks**。

![點擊 Configure.app 中的 Winetricks](images/sikarugir-guide/step-06.png)

7. 在彈出視窗中搜尋 `steam`，勾選 **apps** 分類下的 **`steam`**，點擊 **Run** 並在提示視窗確認 **Yes**。*（Steam 安裝檔下載與執行會花上幾分鐘。）*

![搜尋 apps 下的 steam 並點擊 Run](images/sikarugir-guide/step-07.png)

8. Steam 安裝完成後，接著搜尋 `cjkfonts`、勾選並點擊 **Run**，讓 Steam 與遊戲內的中文、日文、韓文字型能正常顯示。

![搜尋 cjkfonts 並點擊 Run](images/sikarugir-guide/step-08.png)

---

## 4. 設定啟動路徑並安裝遊戲

9. 關閉 Winetricks 視窗，切到 **Configuration**。將以下路徑貼入執行檔文字框，然後關閉視窗：

```text
C:\Program Files (x86)\Steam\steam.exe
```

![在 Configuration 中貼上 C:\Program Files (x86)\Steam\steam.exe](images/sikarugir-guide/step-09.png)

10. 點擊 **Open** 啟動 Steam *（首次啟動更新會需要一些時間）*。

![點擊 Open 啟動 Steam](images/sikarugir-guide/step-10.png)

11. 登入 Steam、安裝你的遊戲，然後在修補容器前**先完全關閉 Steam**。

---

## 5. 套用影片修復

接著回到主說明文件，修補容器內的 `winegstreamer.dll`：

- 繁體中文：[套用修復](../README.zh-TW.md#使用方式)
- English: [Apply the fix](../README.md#usage)
