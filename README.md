# Py2EXE Builder

A simple desktop app that converts Python scripts (`.py`) into standalone executables (`.exe`) using [PyInstaller](https://pyinstaller.org). No command line needed: pick your script, click **Build EXE**, done.

## Features

- Convert any `.py` / `.pyw` script into an executable
- Single-file (`--onefile`) or folder build
- Hide the console window for GUI apps (`--windowed`)
- Custom app name, output folder and icon (`.ico`)
- Bundle extra data files and folders
- Add hidden imports and custom PyInstaller arguments
- Live build log with a Cancel button
- Offers to install or update PyInstaller for you
- Auto-detects Python, or lets you choose a specific interpreter

## Requirements

- **Windows** (PyInstaller builds for the OS it runs on, so use Windows to get a `.exe`)
- **Python 3.8+** installed and added to PATH (download from [python.org](https://www.python.org/downloads/) and tick *Add python.exe to PATH*)
- Internet connection the first time, to install PyInstaller

## Usage

1. Open `Py2EXE_Builder.exe` (or run `python py2exe_gui.py`).
2. Click **Browse...** next to *Python script* and select your `.py` file.
3. Optionally set the app name, output folder, icon and other options.
4. Click **Build EXE**.
5. When it finishes, click **Open output folder** to find your `.exe`.

If PyInstaller is missing, the app will offer to install it.

### Options

| Option | What it does |
|---|---|
| Single file | Packs everything into one `.exe` (`--onefile`) |
| No console window | Hides the terminal for GUI apps (`--windowed`) |
| Clean cache | Clears PyInstaller's cache before building (`--clean`) |
| Hidden imports | Comma-separated modules PyInstaller fails to detect |
| Extra data files | Files or folders bundled next to your program |
| Extra PyInstaller args | Any additional flags passed straight to PyInstaller |
| Python interpreter | Leave blank to auto-detect, or pick a specific `python.exe` |

## Build this app into an exe

```
pip install pyinstaller
pyinstaller --onefile --windowed --name Py2EXE_Builder py2exe_gui.py
```

The result is in `dist\Py2EXE_Builder.exe`.

> The packaged app still needs Python installed on the machine, because it runs PyInstaller through your system Python.

## Troubleshooting

- **"Python not found"**: install Python and tick *Add python.exe to PATH*, or set the path in the *Python interpreter* field.
- **Built exe crashes with a missing module**: add the module name under *Hidden imports* and rebuild.
- **Built exe can't find a file**: add it under *Extra data files* and load it using a path relative to the exe (see PyInstaller's docs on `sys._MEIPASS`).
- **Antivirus flags the exe**: this is a common false positive with PyInstaller one-file builds. Try a folder build (untick *Single file*).

## Project structure

```
py2exe_gui.py   # the whole app (Tkinter GUI + PyInstaller wrapper)
README.md
```

## License

Free to use and modify.
