# ExifTool GUI

<img src="assets/app.png" width="96" alt="Photograph icon with metadata tag">

**Languages:** English (default) | [Português (Brasil)](README.pt-BR.md)

Portable graphical interface to inspect, edit, and organize file metadata and headers with ExifTool.
Independent project, with no affiliation with Phil Harvey or the ExifTool project.

**Test version: 1.6.0-beta.1 · Windows x64 · PolyForm Noncommercial 1.0.0**

## About this project

I'm a developer learning as I go. I built the entire GUI through vibe coding, using Phil Harvey's ExifTool as the foundation and adding workflows for batch editing, renaming, and inspecting headers.

## Copyright, attribution, and Content Credentials

You decide what metadata to keep in your own photos. The app can remove copyright fields and embedded C2PA Content Credentials. Before sharing or commercially reusing someone else's image, get the necessary permission and preserve any required credit and rights information. If you remove a required credit, restore it manually and accurately before sharing. Restoring credit alone does not grant permission to use the image. Depending on the circumstances and applicable law, rights holders may take legal action over unauthorized use or removal of required notices.

Keep an original copy if you need the signed provenance. Retyping metadata cannot recreate a signed Content Credential, and the app's **Verify** action checks the metadata reported by ExifTool without validating C2PA signatures. See the [C2PA FAQ](https://c2pa.org/faqs/).

The **Scripts (AI)** tab runs user-supplied ExifTool commands or Python code without a sandbox. Review scripts before running them. Metadata cleanup alone cannot guarantee anonymity across every file format.

## UI Localization

- **Base and fallback language:** English (`en`) is the base and fallback language. Any missing translation key falls back to English.
- **Supported languages:** English (`en`) and Brazilian Portuguese (`pt-BR`).
- **System mode (`"language": "system"`, default):** Automatically detects the **Windows Display UI language** (via `GetUserPreferredUILanguages` / `GetUserDefaultUILanguage`, falling back to standard locale environment variables on other platforms and ultimately to English).
- **Explicit override:** Choose **Options → Language** in the menu to select **System (Windows UI)**, **English**, or **Português (Brasil)**. Your choice is persisted in `exif_gui_config.json` under `"language"` and normally applied immediately. If an operation is running, the saved choice takes effect when you reopen the app.
- **Contributing translations:** See [CONTRIBUTING.md](CONTRIBUTING.md) for how to add or improve locale files under `locales/`.

## Download and Test

1. Open the **Releases** section of this repository.
2. Download `ExifToolGUI-1.6.0-beta.1-windows-x64.zip` attached to the test release.
   The **Code → Download ZIP** button downloads the source code, not the compiled program.
3. Extract the archive into a folder of your choice, such as `Documents\ExifToolGUI`.
4. Open `ExifToolGUI.exe`. You do not need to install Python, Perl, or ExifTool.

ExifTool is already bundled. On startup, components are extracted to a temporary folder. The program does not require installation or administrator privileges.
Distributed builds do not have a publisher code-signing signature.

Test on copies of your files first and keep backups enabled.
This is a beta release: the build pipeline targets Windows x64; Windows 10/11 x64 are the target environments, not a guarantee of testing across every Windows build.
There is no macOS or Linux package in this release.

## Features

- Add files and folders, including via drag and drop.
- Edit common fields and inspect all available tags.
- Rename single files or batches with live preview and collision checks.
- Save, reload, clone metadata, and shift or sync dates.
- Clean GPS, AI/C2PA markers, or run a deep clean preserving image essentials.
- Verify metadata consistency reported by ExifTool after operations.
- Copy/export metadata in JSON, CSV, and TXT; multi-select tags.
- Inspect saved headers and values without external binary decoders, with horizontal scrolling and optional word wrap.
- Use signature presets, light/dark themes (with System mode), operation log, and the Scripts (AI) tab.

## Configuration

The program saves `exif_gui_config.json` next to the executable when the folder is writable; otherwise it uses `%APPDATA%\ExifToolGUI`.
Administrator rights are not required to save preferences.
Personal settings, saved scripts/presets, and file paths are excluded from the repository.

## Building from Source

Requirements: **Windows x64, Python 3.11 x64 with the `py` launcher, and internet access**.

```bat
build.bat
```

The script creates `.venv`, installs `requirements.txt`, downloads ExifTool, verifies its SHA-256 checksum, extracts it to a temporary build folder, runs the test suite, and packages the executable.
You do not need to place ExifTool manually in the project folder.

Outputs:

- `dist/ExifToolGUI.exe`
- `dist/ExifToolGUI-1.6.0-beta.1-windows-x64.zip` — public package with licenses.
- `dist/SHA256SUMS.txt` — checksum of the ZIP.

Distribute the complete ZIP so license notices remain accessible.
The build pins direct dependencies, though byte-for-byte identical binaries across machines are not guaranteed.

## Verified ExifTool Download

`exiftool.lock.json` pins version **13.59**, the SourceForge URL, and the expected SHA-256 hash. The build never auto-fetches unverified newer versions. Cached downloads in `.cache` are also re-verified on every run. If the hash mismatches, the build aborts with no bypass option.

To update ExifTool, inspect the new official distribution, confirm its version and checksum from a trusted source, update `exiftool.lock.json`, and run the tests.
The lockfile hash pins reviewed bytes; it is not an upstream author signature.

## Tests and Continuous Integration

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The workflow in `.github/workflows/build.yml` builds on Windows, runs tests, and uploads the ZIP as a GitHub Actions artifact. It does **not** publish Releases automatically.
To publish a test release, follow [PUBLISHING.md](PUBLISHING.md).

## License, Forks, Translations, and Credits

This project's original code, locale files, scripts, and icon are licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). Use must comply with the permitted noncommercial purposes in that license; it does not grant a general commercial license.
This project is **source-available for noncommercial use**, not an unrestricted open-source license.

**Forks and translations:** Forks, modifications, and community translations remain subject to the existing project license (`PolyForm Noncommercial License 1.0.0` in [LICENSE](LICENSE)) and must preserve third-party notices.

ExifTool and other dependencies keep their own licenses. The noncommercial restriction on this GUI does not alter rights to those components. Read [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

- [ExifTool, by Phil Harvey](https://exiftool.org/)
- [Windows distribution, by Oliver Betz](https://oliverbetz.de/pages/Artikel/ExifTool-for-Windows)
- [Pillow](https://python-pillow.github.io/), [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2), and [PyInstaller](https://pyinstaller.org/)

## Donations

If you'd like to support this tool or my future projects, you can [buy me a coffee on Ko-fi](https://ko-fi.com/satls).

To report issues or contribute code/translations, follow [CONTRIBUTING.md](CONTRIBUTING.md).
