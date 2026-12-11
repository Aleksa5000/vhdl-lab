import re
from dataclasses import dataclass, field
from pathlib import Path


TIME_UNITS = {"fs": 1, "ps": 10**3, "ns": 10**6, "us": 10**9, "ms": 10**12, "s": 10**15}


@dataclass
class Signal:
    name: str
    width: int
    changes: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class Waveform:
    signals: list[Signal]
    tick_fs: int
    end: int


def read_vcd(path: Path) -> Waveform:
    if path.stat().st_size > 5_000_000:
        raise ValueError("The VCD file is larger than 5 MB. Shorten the simulation.")

    scope = []
    signals = []
    series = {}
    declaration = []
    tick_fs = 1
    now = 0
    with path.open(encoding="ascii", errors="replace") as stream:
        for line in stream:
            declaration.extend(line.split())
            if not declaration or declaration[-1] != "$end":
                continue
            directive, *values = declaration[:-1]
            declaration.clear()
            if directive == "$enddefinitions":
                break
            if directive == "$timescale":
                match = re.fullmatch(r"(\d+)(fs|ps|ns|us|ms|s)", "".join(values))
                if match:
                    tick_fs = int(match[1]) * TIME_UNITS[match[2]]
            elif directive == "$scope" and len(values) >= 2:
                scope.append(values[1])
            elif directive == "$upscope" and scope:
                scope.pop()
            elif directive == "$var" and len(values) >= 4:
                _, width, code, *name = values
                changes = series.setdefault(code, [])
                signals.append(Signal(".".join([*scope, "".join(name)]), int(width), changes))
        else:
            raise ValueError("The VCD header is incomplete.")

        for line in stream:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                now = int(line[1:])
                continue
            if line[0] in "bBrR":
                values = line[1:].split()
                if len(values) != 2:
                    continue
                value, code = values
            elif line[0] in "01xXzZuUwWlLhH-":
                value, code = line[0], line[1:]
            else:
                continue
            if code in series:
                changes = series[code]
                if changes and changes[-1][0] == now:
                    changes[-1] = (now, value)
                elif not changes or changes[-1][1] != value:
                    changes.append((now, value))

    return Waveform(signals, tick_fs, now)
