import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from waveforms import Waveform, read_vcd


TOKENS = re.compile(
    r'--[^\n]*|"(?:""|[^"\n])*"|\x27[^\n]\x27|\\[^\\\n]+\\|[\w]+|[^\s]'
)
ENTITY_NAME = r"[a-zA-Z](?:[a-zA-Z0-9]|_(?=[a-zA-Z0-9]))*"
STOP_TIME = re.compile(r"[1-9][0-9]{0,8}(?:fs|ps|ns|us|ms|sec|min|hr)")
SOURCE_LOCATION = re.compile(
    r"^(?:.*[/\\])?(design|testbench)\.vhd:(\d+)(?::(\d+))?:\s*(.*)$"
)
REPORT = re.compile(r"^@(\S+):\((assertion|report) (note|warning|error|failure)\):\s*(.*)$")


def infer_top(source: str) -> str:
    tokens = [match[0] for match in TOKENS.finditer(source) if not match[0].startswith("--")]
    entities = [name for keyword, name, following in zip(tokens, tokens[1:], tokens[2:])
                if keyword.lower() == "entity" and following.lower() == "is"
                and re.fullmatch(ENTITY_NAME, name)]
    return entities[0] if len(entities) == 1 else ""


@dataclass
class Diagnostic:
    message: str
    file: str = ""
    line: int = 0
    column: int = 1
    hint: str = ""
    outcome: str = ""


def explain(message: str) -> str:
    lowered = message.lower()
    if 'missing ";"' in lowered or re.search(r"';' (?:is )?expected", lowered):
        return "Check the end of this and the previous statement. A semicolon may be missing."
    if "no declaration for" in lowered:
        return "Check the name, its declaration and the matching library/use clauses."
    if any(pattern in lowered for pattern in ("can't match", "cannot match", "type mismatch", "no function declarations for operator")):
        return "Check the types, signal widths and whether a conversion is needed."
    if "cannot find entity" in lowered or "architecture" in lowered and "obsoleted" in lowered:
        return "Check the entity name and that its architecture is in the editor."
    return ""


def parse_output(output: str) -> list[Diagnostic]:
    diagnostics = []
    for line in output.splitlines():
        location = SOURCE_LOCATION.fullmatch(line)
        if location:
            file, row, column, message = location.groups()
            diagnostic = Diagnostic(message, file, int(row), int(column or "1"), explain(message))
            report = REPORT.fullmatch(message)
            if report:
                time, kind, severity, detail = report.groups()
                if severity in {"error", "failure"}:
                    diagnostic.outcome = "failed"
                elif kind == "report" and severity == "note" and detail.startswith("PASS:"):
                    diagnostic.outcome = "passed"
                    detail = detail.removeprefix("PASS:").strip()
                elif severity == "warning":
                    diagnostic.outcome = "warning"
                diagnostic.message = f"{time} · {detail}"
            diagnostics.append(diagnostic)
        elif line.strip():
            diagnostics.append(Diagnostic(line, hint=explain(line)))
    return diagnostics


@dataclass
class SimulationResult:
    status: str
    diagnostics: list[Diagnostic] = field(default_factory=list)
    output: str = ""
    waveform: Waveform | None = None


def simulate(design: str, testbench: str, top: str, stop_time: str, executable: str) -> SimulationResult:
    if not design.strip() or not testbench.strip():
        return SimulationResult("Enter a design and a testbench in their tabs.")
    top = top.strip() or infer_top(testbench)
    valid_top = re.fullmatch(ENTITY_NAME, top)
    stop_time = stop_time.strip().lower()
    if not STOP_TIME.fullmatch(stop_time):
        return SimulationResult("Enter the stop time as a positive integer and a unit without a space (e.g. 100ns).")
    executable = shutil.which(executable)
    if not executable:
        return SimulationResult("GHDL not found. Choose ghdl.exe with the GHDL button.")

    diagnostics = []
    log = []
    commands = [
        ("Design analysis", ["-a", "--std=08", "design.vhd"]),
        ("Testbench analysis", ["-a", "--std=08", "testbench.vhd"]),
        ("Elaboration", ["-e", "--std=08", top]),
        ("Simulation", ["-r", "--std=08", top, f"--stop-time={stop_time}",
                        "--assert-level=error", "--vcd=signals.vcd"]),
    ]
    status = "Simulation finished"
    waveform = None
    with tempfile.TemporaryDirectory(prefix="vhdl-lab-") as directory:
        work = Path(directory)
        for name, source in (("design.vhd", design), ("testbench.vhd", testbench)):
            (work / name).write_text(source, encoding="utf-8")
        for stage, arguments in commands:
            if stage == "Elaboration" and not valid_top:
                status = "Enter the testbench entity name in the Entity field."
                break
            log.append(f"[{stage}] ghdl {' '.join(arguments)}\n")
            try:
                result = subprocess.run(
                    [str(Path(executable).resolve()), *arguments], cwd=work, timeout=12,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    encoding="utf-8", errors="replace", check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except subprocess.TimeoutExpired as error:
                partial_output = (error.stdout or b"").decode("utf-8", errors="replace")
                log.append(partial_output)
                diagnostics.extend(parse_output(partial_output))
                status = f"{stage} · stopped after a 12 s timeout"
                break
            log.append(result.stdout)
            diagnostics.extend(parse_output(result.stdout))
            if result.returncode:
                status = f"{stage} · error"
                break

        vcd = work / "signals.vcd"
        if vcd.is_file():
            try:
                waveform = read_vcd(vcd)
            except (OSError, ValueError) as error:
                diagnostics.append(Diagnostic(f"Waveform · {error}"))

    return SimulationResult(status, diagnostics, "\n".join(log), waveform)
