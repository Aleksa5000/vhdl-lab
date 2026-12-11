# VHDL Lab

VHDL Lab is a desktop app for writing, checking and simulating VHDL-2008 code. Results, GHDL messages and a signal waveform are shown in the same window.

![VHDL Lab](docs/screenshot.png)

## Running on Windows

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Download and extract [GHDL for Windows x64](https://github.com/ghdl/ghdl/releases/tag/v6.1.0). On the release page choose `ghdl-mcode-6.1.0-ucrt64.zip`.
3. Open PowerShell in the repository folder and start the app.

   ```powershell
   uv run app.py
   ```

   uv installs Python and PySide6 (Qt) for you. Without uv: `pip install pyside6`, then `python app.py` (Python 3.10+).

4. If `ghdl` is not on `PATH`, click **GHDL…** and choose `bin\ghdl.exe` from the extracted folder. You can also set the path for every launch with the `GHDL` environment variable.

## Using the app

- Write the circuit in **Design** and the code that drives inputs and checks outputs in **Testbench**. **Open** and **Save** work on the active tab. Files are UTF-8.
- Press **F5** (or **Ctrl+Enter**). If the testbench has exactly one entity, its name is detected automatically. Put the simulation limit in **Stop time**, e.g. `100ns`.
- Click a message in the **Results** tab to jump to that line in the editor. Common errors come with a short explanation. The raw messages are in the **GHDL output** tab.
- In the **Signals** tab pick signals and click the diagram to read their values at that moment. The **+** and **−** buttons or **Ctrl + wheel** change the zoom, **Shift + wheel** scrolls in time, and **⤢** fits the whole run. Buses are shown in hexadecimal. The view covers the signals GHDL exports to VCD, up to 16 selected signals at once.

![Signals](docs/signals.png)

## Checks in the testbench

Use `assert` with a message and `severity error` or `severity failure`. The app shows the time and text of the first such failed check, and GHDL stops the simulation. To also see individual passes, after a successful check print a `report` with `severity note` and the `PASS:` prefix. VHDL does not print a successful `assert`, so the pass count follows the messages the testbench reported.

## License

[MIT](LICENSE) · Aleksa Djorovic
