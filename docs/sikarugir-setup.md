# Sikarugir & Steam Setup Guide (macOS)

[![English](https://img.shields.io/badge/lang-English-blue.svg)](sikarugir-setup.md)
[![繁體中文](https://img.shields.io/badge/語言-繁體中文-lightgrey.svg)](sikarugir-setup.zh-TW.md)

Step-by-step walkthrough to install [Sikarugir](https://github.com/Sikarugir-App/Sikarugir), create a Wine wrapper with Steam, and prepare it for [sikarugir-ue-video-fix](../README.md).

---

## 1. Install Sikarugir

> [!CAUTION]
> Always install from the official [Sikarugir-App/Sikarugir](https://github.com/Sikarugir-App/Sikarugir) repository. As warned by the Sikarugir team, `sikarugir.com` is **not** affiliated with the project.

**Requirements:** macOS 14.6 or later and [Homebrew](https://brew.sh/).

1. If you are on Apple Silicon (M1–M4), install **Rosetta 2**:

```bash
/usr/sbin/softwareupdate --install-rosetta --agree-to-license
```

2. Install Sikarugir via Homebrew:

```bash
brew upgrade
brew trust Sikarugir-App/sikarugir
brew install --cask Sikarugir-App/sikarugir/sikarugir
```

3. Open **Sikarugir Creator** from `/Applications` (or Spotlight).

---

## 2. Create the Steam Wrapper

1. Leave **Template** untouched, select **`WS12WineSikarugir10.0_6`** as the engine, and click **Create**.

![Select engine WS12WineSikarugir10.0_6 and click Create](images/sikarugir-guide/step-01.png)

2. Name the wrapper `Steam.app` (or any name you prefer) and click **Save**.

![Name the wrapper Steam.app and click Save](images/sikarugir-guide/step-02.png)

3. Click **Show It** to reveal the wrapper in Finder (by default under `~/Applications/Sikarugir/`).

![Click Show It to open the wrapper location in Finder](images/sikarugir-guide/step-03.png)

4. Right-click `Steam.app` and select **Show Package Contents**.

![Right-click the wrapper and choose Show Package Contents](images/sikarugir-guide/step-04.png)

5. Open the `Contents` folder and double-click **`Configure.app`**.

![Double-click Configure.app inside Contents](images/sikarugir-guide/step-05.png)

---

## 3. Install Steam and CJK Fonts via Winetricks

6. Click **Winetricks** at the bottom-centre of the Configure window.

![Click Winetricks in Configure.app](images/sikarugir-guide/step-06.png)

7. In the Winetricks window, search for `steam`, check **`steam`** under **apps**, click **Run**, and confirm **Yes** on the prompt. *(This takes a few minutes while Steam's installer downloads and runs.)*

![Search for steam under apps and click Run](images/sikarugir-guide/step-07.png)

8. After Steam finishes installing, search for `cjkfonts`, check it, and click **Run** so Chinese, Japanese, and Korean text renders properly in Steam and games.

![Search for cjkfonts and click Run](images/sikarugir-guide/step-08.png)

---

## 4. Configure Launch Path and Install Your Game

9. Close the Winetricks window and switch to **Configuration**. Paste the following path into the executable text box, then close the window:

```text
C:\Program Files (x86)\Steam\steam.exe
```

![Paste C:\Program Files (x86)\Steam\steam.exe in Configuration](images/sikarugir-guide/step-09.png)

10. Click **Open** to start Steam *(the first startup takes a while while Steam updates)*.

![Click Open to launch Steam](images/sikarugir-guide/step-10.png)

11. Sign in to Steam, install your game, and then **quit Steam completely** before patching the wrapper.

---

## 5. Apply the Video Fix

Continue with the main guide to patch `winegstreamer.dll` inside your wrapper:

- English: [Apply the fix](../README.md#usage)
- 繁體中文：[套用修復](../README.zh-TW.md#使用方式)
