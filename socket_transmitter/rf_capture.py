"""Guide a remote capture with sigrok and generate a YAML timing file."""

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from itertools import groupby
from pathlib import Path
from statistics import median
from time import sleep


PLUG_CODES = Path(__file__).resolve().parent / "plug_codes"


# The receivers used with this tool output random noise whenever no remote is
# transmitting, so the line never idles cleanly. Each capture starts with a
# short quiet period (before the button is pressed) that is used to measure
# that noise. Real pulses are much longer than noise pulses, so anything
# shorter than the longest noise pulse (plus a margin) is ignored.
NOISE_WINDOW_S = 0.5  # start of each capture that is treated as noise only
NOISE_MARGIN = 1.5  # real pulses must be this much longer than the longest noise pulse
SYNC_GAP_FACTOR = 5  # an idle run this many times the typical one separates two frames


def read_runs(path):
    """Read a sigrok CSV (one row per sample) as runs of (high, samples)."""
    with path.open(encoding="utf-8-sig") as source:
        lines = (line.strip() for line in source)
        lines = (line for line in lines if line and not line.startswith(";"))
        header = next(lines, "")
        if not header or "," in header:
            raise ValueError(f"expected one channel in the capture, found {header!r}")
        runs = []
        for level, group in groupby(lines):
            if level not in ("0", "1"):
                raise ValueError(f"unknown digital level {level!r}")
            runs.append((level == "1", sum(1 for _ in group)))
    return runs


def extract_press(runs, sample_rate, idle_high, min_pulse_us):
    """Find the press in a noisy capture. Returns (pulses, noise_us, threshold_us)."""
    if len(runs) < 2:
        raise ValueError(
            "the line never changed, so no signal reached the analyser. "
            "Check the receiver power, the DATA wire to D0 and that the remote is in range"
        )

    # Measure the noise: the longest pulse seen before the button is pressed.
    window = NOISE_WINDOW_S * sample_rate
    position = noise = 0
    for _, length in runs:
        position += length
        if position > window:
            break
        noise = max(noise, length)
    if min_pulse_us is None:
        threshold = noise * NOISE_MARGIN
    else:
        threshold = min_pulse_us * sample_rate / 1_000_000
    to_us = 1_000_000 / sample_rate

    # The press is the longest unbroken stretch of pulses above the threshold.
    chains, current = [], []
    for run in runs:
        if run[1] >= threshold:
            current.append(run)
        elif current:
            chains.append(current)
            current = []
    if current:
        chains.append(current)
    if not chains:
        raise ValueError(
            f"no pulses longer than {threshold * to_us:.0f} µs found, "
            "so the remote was not heard. Press the button when prompted"
        )
    chains.sort(key=len, reverse=True)
    press = chains[0]
    if len(chains) > 1 and len(chains[1]) >= max(10, len(press) // 10):
        raise ValueError(
            f"the signal is split into pieces ({len(press)} and {len(chains[1])} pulses), "
            "so noise may be getting into the press. Try again closer to the receiver"
        )

    # The receiver needs a few ms to lock on, so the first frame is usually
    # cut short. Drop it if a gap between frames shows where it ends.
    idle_runs = [length for high, length in press if high == idle_high]
    typical = median(idle_runs) if idle_runs else 0
    for index, (high, length) in enumerate(press):
        if high == idle_high and typical and length >= SYNC_GAP_FACTOR * typical:
            if len(press) - index - 1 >= 2:
                press = press[index + 1 :]
            break

    start, end = 0, len(press)
    while start < end and press[start][0] == idle_high:
        start += 1
    while end > start and press[end - 1][0] == idle_high:
        end -= 1
    press = press[start:end]
    if len(press) < 2:
        raise ValueError("no complete press found in the capture")

    pulses = [
        (high, (length * 1_000_000_000 + sample_rate // 2) // sample_rate)
        for high, length in press
    ]
    return pulses, noise * to_us, threshold * to_us


def read_pulses(path, sample_rate, idle_high, min_pulse_us=None):
    pulses, noise_us, threshold_us = extract_press(
        read_runs(path), sample_rate, idle_high, min_pulse_us
    )
    print(
        f"Noise pulses up to {noise_us:.0f} µs, ignoring anything under {threshold_us:.0f} µs."
    )
    return pulses


def describe_timing(pulses, idle_high):
    """Summarise a press: short and long pulse widths, the gap between frames
    and the pulses in each frame. Assumes pulse-width coding (a short active
    pulse is a 0, a long one is a 1, with a long idle gap between frames).
    Returns None if the press does not look like that."""
    idle = [duration for high, duration in pulses if high == idle_high]
    active = sorted(duration for high, duration in pulses if high != idle_high)
    if not idle or len(active) < 4:
        return None
    gap_limit = SYNC_GAP_FACTOR * median(idle)
    gaps = [duration for duration in idle if duration >= gap_limit]
    low, high = active[len(active) // 20], active[-1 - len(active) // 20]
    if not gaps or high < 2 * low:
        return None
    middle = (low + high) / 2

    frames, current = [], []
    for level, duration in pulses:
        if level == idle_high:
            if duration >= gap_limit and current:
                frames.append(current)
                current = []
        else:
            current.append(duration)
    if current:
        frames.append(current)
    codes = Counter(
        "".join("1" if duration >= middle else "0" for duration in frame)
        for frame in frames
    )
    code, matching = codes.most_common(1)[0]
    return {
        "short_ns": round(median(d for d in active if d < middle)),
        "long_ns": round(median(d for d in active if d >= middle)),
        "gap_ns": round(median(gaps)),
        "pulses": len(code),
        "code": code,
        "frames": len(frames),
        "odd": len(frames) - matching,
    }


def format_timing(timing):
    text = (
        f"Short {timing['short_ns'] / 1000:.0f} µs, long {timing['long_ns'] / 1000:.0f} µs, "
        f"gap {timing['gap_ns'] / 1_000_000:.1f} ms, {timing['pulses']} pulses x {timing['frames']} frames, "
        f"code {timing['code']}"
    )
    if timing["odd"]:
        text += f" ({timing['odd']} frames differ)"
    return text


def yaml_bool(value):
    return "true" if value else "false"


def write_yaml(path, captures, idle_high, timings=None):
    """Write every code for one plug type to a single YAML file. Code names
    are quoted so that names like "on" or "no" are not read back as booleans
    by YAML 1.1 parsers."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        output.write(
            "# Measured RF timings. Generated by rf-capture.\n"
            "# Each pulse is [high, duration_ns].\n"
            f"plug: {json.dumps(path.stem)}\n"
            f"idle_high: {yaml_bool(idle_high)}\n"
        )
        if timings:
            values = list(timings.values())
            output.write(
                "# Protocol timing (median over all captures) and the pulses of one frame of each code.\n"
                "# Decoded from the pulses: a short active pulse is 0 and a long one is 1.\n"
                "timing:\n"
                f"  short_us: {round(median(t['short_ns'] for t in values) / 1000)}\n"
                f"  long_us: {round(median(t['long_ns'] for t in values) / 1000)}\n"
                f"  gap_us: {round(median(t['gap_ns'] for t in values) / 1000)}\n"
                f"  pulses_per_frame: {Counter(t['pulses'] for t in values).most_common(1)[0][0]}\n"
                "frames:\n"
            )
            for name, timing in timings.items():
                output.write(f"  {json.dumps(name)}: {json.dumps(timing['code'])}\n")
        output.write("codes:\n")
        for name, pulses in captures:
            output.write(f"  {json.dumps(name)}:\n")
            for high, duration in pulses:
                output.write(f"    - [{yaml_bool(high)}, {duration}]\n")


def output_path(name):
    """One YAML file per plug type, e.g. "EasyOn EasyOff" -> EasyOnEasyOff.yaml."""
    name = re.sub(r"[^A-Za-z0-9]+", "", name)
    if not name:
        raise ValueError("plug name must contain an ASCII letter or digit")
    return PLUG_CODES / f"{name}.yaml"


def slug(label):
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


def count(prompt, default):
    while True:
        answer = input(f"{prompt} [{default}]: ").strip()
        if not answer:
            return default
        if answer.isascii() and answer.isdecimal() and 0 < int(answer) <= 100:
            return int(answer)
        print("Enter a whole number between 1 and 100.")


def label(prompt, default):
    while True:
        answer = input(f"{prompt} [{default}]: ").strip() or default
        if slug(answer):
            return answer
        print("Include at least one ASCII letter or digit.")


def capture(args, name, directory):
    session = directory / f"{name}.sr"
    samples = directory / f"{name}.csv"
    duration = math.ceil((args.hold + 2.5) * 1000)
    command = [
        "sigrok-cli",
        "-d",
        args.driver,
        "-C",
        args.input,
        "--config",
        f"samplerate={args.sample_rate}",
        "--time",
        str(duration),
        "-o",
        str(session),
    ]
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=log
        ) as process:
            try:
                print("Recording idle…", flush=True)
                sleep(1)
                if process.poll() is None:
                    print(f"PRESS AND HOLD now ({args.hold:g} seconds)", flush=True)
                    sleep(args.hold)
                    print("RELEASE now", flush=True)
                status = process.wait(timeout=10)
            finally:
                if process.poll() is None:
                    process.kill()
        if status or not session.is_file():
            log.seek(0)
            detail = log.read().decode(errors="replace").strip()
            raise RuntimeError(detail or "sigrok did not save a capture")

    subprocess.run(
        [
            "sigrok-cli",
            "-i",
            str(session),
            "-O",
            "csv:label=channel:time=false:dedup=false",
            "-o",
            str(samples),
        ],
        check=True,
        timeout=60,
    )

    try:
        return read_pulses(
            samples, args.sample_rate, args.idle == "high", args.min_pulse_us
        )
    except ValueError as error:
        # Keep the raw capture so it can be opened in PulseView.
        kept = directory.parent / f"failed_{name}"
        kept.mkdir(exist_ok=True)
        for path in (session, samples):
            shutil.copy(path, kept / path.name)
        raise ValueError(f"{error}. Raw capture kept in {kept}") from error


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("captures"),
        help="parent directory for new capture sessions (default: captures)",
    )
    parser.add_argument("--driver", default="fx2lafw", help="sigrok device driver")
    parser.add_argument(
        "--input", default="D0", help="wired sigrok input (default: D0)"
    )
    parser.add_argument("--sample-rate", type=int, default=1_000_000, metavar="HZ")
    parser.add_argument("--hold", type=float, default=3.0, metavar="SECONDS")
    parser.add_argument("--idle", choices=("low", "high"), default="low")
    parser.add_argument(
        "--min-pulse-us",
        type=float,
        metavar="US",
        help="ignore pulses shorter than this instead of measuring the noise automatically",
    )
    args = parser.parse_args()

    if args.sample_rate <= 0 or not 0 < args.hold <= 30:
        parser.error(
            "use a positive sample rate and a hold time between 0 and 30 seconds"
        )
    if args.min_pulse_us is not None and args.min_pulse_us <= 0:
        parser.error("--min-pulse-us must be positive")
    if not shutil.which("sigrok-cli"):
        parser.error("sigrok-cli is missing. On macOS, run brew install sigrok-cli.")
    try:
        subprocess.run(
            ["sigrok-cli", "-d", args.driver, "--show"],
            check=True,
            timeout=15,
            stdout=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError) as error:
        parser.error(
            f"cannot open the analyser with {args.driver}: {error}. Try sigrok-cli --scan."
        )

    remote = label("Plug type", "EasyOnEasyOff")
    button_count = count("Buttons per remote channel", 2)
    channel_count = count("Remote channels", 5)
    buttons = [
        label(f"Button {index}", {1: "ON", 2: "OFF"}.get(index, f"B{index}"))
        for index in range(1, button_count + 1)
    ]
    channels = [
        label(f"Channel {index}", f"A{index}") for index in range(1, channel_count + 1)
    ]
    plan = [
        (f"{channel} {button}", f"{slug(channel)}_{slug(button)}")
        for channel in channels
        for button in buttons
    ]
    if len({name for _, name in plan}) != len(plan):
        parser.error("channel and button labels must produce distinct capture names.")

    output = output_path(remote)
    if output.exists():
        parser.error(f"{output} already exists. Choose a new plug type name.")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix=f"{slug(remote)}_", dir=args.output_dir))
    print(f"Saving {len(plan)} button captures to {directory}")
    captures = []
    timings = {}
    for index, (prompt, name) in enumerate(plan, 1):
        while True:
            action = input(
                f"\n[{index}/{len(plan)}] {prompt}. Enter to arm, or q to quit: "
            )
            if action.strip().lower() == "q":
                return 1
            try:
                with tempfile.TemporaryDirectory(dir=directory) as attempt:
                    attempt = Path(attempt)
                    pulses = capture(args, name, attempt)
                    for path in attempt.iterdir():
                        path.rename(directory / path.name)
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
            ) as error:
                print(
                    f"Capture failed for {prompt}: {error}\nTry again after checking the signal."
                )
                continue
            captures.append((name, pulses))
            duration_ms = sum(duration for _, duration in pulses) / 1_000_000
            print(f"Saved {prompt} ({len(pulses)} pulses, {duration_ms:.3f} ms).")
            timing = describe_timing(pulses, args.idle == "high")
            if timing:
                timings[name] = timing
                print(format_timing(timing))
            break

    write_yaml(output, captures, args.idle == "high", timings)
    print(f"Generated {output}")
    return 0


def main():
    try:
        return run()
    except (KeyboardInterrupt, EOFError):
        print(
            "\nCapture stopped. Completed captures are still on disk.", file=sys.stderr
        )
        return 1
    except OSError as error:
        print(f"rf-capture: {error}", file=sys.stderr)
        return 1
