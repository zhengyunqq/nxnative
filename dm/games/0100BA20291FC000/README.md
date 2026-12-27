# Ooe (`0100BA20291FC000`)

The [profile](game.tsv) registers the base cartridge release (`v0`, `1.0.0`, published by HUNEX CO.,LTD.). It uses Unity 6000.3.20f1 IL2CPP, FMOD, Nintendo SDK 22.2.5 and NVN 55.15. `subsdk0` is `NintendoSDK_movie`, and `Plugins/libunas.nro` is registered by `.nrr` and loaded at run time through `nn::ro`.

## What it needs

- **Mouse state handle hook:** `Plugins/libunas.nro` calls `nn::hid::GetMouseState(MouseState*, const MouseHandle&)` during startup; without the HLE hook in [PR #4543](https://github.com/seedds/nxnative/pull/4543), `sdk` aborts at boot (`Result 0x7aca`).
- **Tegra X1 ZCull storage size:** Unity 6000.3 sizes its swapchain + depth + ZCull pool from `GetStorageSize`, `GetStorageAlignment` (64 KiB for compressible targets), and `GetZCullStorageSize`. Commit `1bc74442` (`0xffe0` for 1920 × 1080 depth) keeps the third swapchain color target inside the pool.
- **Hunex `HPAC` shader split:** Font (`TextMeshPro/Distance Field` in `FONTS/REIMIN{,_KO,_ZC,_ZT}`) and UI (`unas/unas_BasicTransitionVCT_title` in `UI/TITLE`) shaders live in `UnityFS` bundles packed inside `Data/StreamingAssets/data.hpb` (`data.hph` / `data.hpb`). Without the `HPAC` reader in `shader_split.py`, subtitle and UI transition draws miss the shader map and text renders blank. [UnityFS shader bundles in Hunex HPAC archives](../../../docs/reference/shaders.md#unityfs-shader-bundles-in-hunex-hpac-archives)
- **Address regions and depth mode:** The NPDM declares 16 MiB of system resource and Unity 6 reserves its own address regions. The shared SDK matcher (`AddressRegionManager node area 1 GB → 62 MB` at `sdk+0x14df00` / `0x14df6c`) matches automatically. The game sets NVN `depth_mode zero`, which the profile matches for offline pipeline bases. No game-specific code patches are needed.

## Graphics

The splitter extracts **5,119** shader stages (92 compute, 1 geometry, 2,515 pixel, 2,511 vertex; 5,108 from `Data/` — including 100 unique stages added by `data.hpb` — and 11 GLSLC outputs from `main`), with 2,508 variation pairs (+ 3 cover) and zero unreadable files across all four `.hph`/`.hpb` archives (`data`, `adv`, `bgm`, `voice`). All 5,119 shaders compiled for iOS with zero failures and zero undecoded bindings.

## Validation

Tested on an Apple silicon Mac (development host boot check through the swapchain and title screen) and on an iPhone Air (iOS 27.3.1, via NX2Apple) through the title screen, menus, and opening visual novel scenes past frame 3,900. Dialogue subtitles, UI transitions, and audio worked cleanly with zero `[RED]` lines and zero unimplemented calls. On the iPhone Air at frame 3,300–3,900: resident memory 1,764 MB (headroom 6,425 MB), GPU allocated 654 MB, 5,112 shader libraries loaded (0 failed), GPU time p50 3.76–5.97 ms, CPU energy 0.05–0.11 W.

## Frame rate

The game runs natively at 60 fps (`vSyncCount 1`, no frame-rate patch needed). On the iPhone Air, settled title and dialogue scenes held **59.9–60.0 fps** (frame time p50 16.66–16.89 ms, p95 17.05–19.94 ms).

## Open

- `pso_manifest.tsv.gz` has not been recorded yet.
- Standalone Mac app (`--platform mac-app`) and later chapters beyond the opening scenes remain unverified.
