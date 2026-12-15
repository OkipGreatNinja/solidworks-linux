# solidworks-linux

3DEXPERIENCE SOLIDWORKS (for example SOLIDWORKS for Makers) on Arch or Debian based Linux, with a patched Wine. No VM, no Bottles, no root at run time, and Dassault's files are never modified.

**Full documentation: https://okipgreatninja.github.io/solidworks-linux/**

> **Experimental.** Dassault Systèmes does not support Linux. Tested on CachyOS
> (Hyprland, NVIDIA RTX 3070 Ti) with SOLIDWORKS 2027: sign-in, install, modelling,
> saving and opening parts work. Debian based systems and AMD/Intel-only graphics
> are **not tested yet**.

## Quick start

```bash
git clone https://github.com/OkipGreatNinja/solidworks-linux.git ~/.local/opt/solidworks-linux
ln -sf ~/.local/opt/solidworks-linux/swl ~/.local/bin/swl

swl doctor        # what's missing
swl deps          # installs packages with pacman or apt-get (asks for sudo)
swl build-wine    # patched Wine, 15-30 min
swl prefix        # .NET 4.8, fonts, runtimes
swl webview2 ~/Downloads/Microsoft.WebView2.FixedVersionRuntime.<ver>.x64.cab
swl browser       # sign in, download the 3DEXPERIENCE Launcher
swl launcher ~/Downloads/<Launcher>.msi
# press Install on SOLIDWORKS in the platform, then:
swl media
swl answers --tenant OI000123456 --region us1
swl cafs          # 7.6 GB, verified
swl install
swl run           # or start it from the 3DEXPERIENCE page (swl browser)
```

Each step is explained in the [documentation](https://okipgreatninja.github.io/solidworks-linux/#install).

## What's here

| Path | What it holds |
|---|---|
| `swl` | The script that does every step |
| `wine-patches/` | 39 source patches for Wine 11.23 + staging, each with an explanatory commit message |
| `data/` | Installer archive lists, from the community project (see `NOTICE`) |
| `tools/win-browser.py` | Makes a Chromium window report Windows, so the platform offers the Windows download |
| `docs/` | The documentation site |

## Licence

LGPL 2.1 or later, like Wine. See `LICENSE` and `NOTICE`. SOLIDWORKS and 3DEXPERIENCE are trademarks of Dassault Systèmes; this project is not affiliated with Dassault and does not touch licensing: you sign in with your own account.
