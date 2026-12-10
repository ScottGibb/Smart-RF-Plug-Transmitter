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
from datetime import datetime
from itertools import groupby
from pathlib import Path
from statistics import median
from time import sleep


REPO_PLUG_CODES = Path(__file__).resolve().parents[1] / "rf_transmitter" / "plug_codes"
PLUG_CODES = REPO_PLUG_CODES if REPO_PLUG_CODES.is_dir() else Path("plug_codes")


# The receivers used with this tool output random noise whenever no remote is
# transmitting, and that noise changes from capture to capture, so it cannot
# be filtered out by pulse length. A remote's signal is different: it repeats
# the same frame again and again with an identical idle gap between frames, at
# a steady interval. The press is found by looking for that pattern.
MIN_GAP_US = 1500  # shortest idle stretch that can be the gap between frames
MAX_PERIOD_S = 0.25  # longest time between two frames
MIN_GAPS = 5  # a real press repeats its gap at least this many times
LENGTH_TOLERANCE = 0.03  # gaps must match in length to within this fraction
PERIOD_TOLERANCE = 0.02  # and repeat at a steady interval to within this fraction
FRAME_MATCH = 0.8  # this fraction of frames must contain the same number of pulses
SYNC_GAP_FACTOR = 5  # an idle run this many times the typical one separates two frames
DEFAULT_REPLAY_FRAMES = 10
FRAME_TIMING_TOLERANCE = 0.10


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


def find_repeating_gaps(candidates, sample_rate):
    """Find the longest series of gaps that have the same length and repeat at
    a steady interval. candidates is a list of (run index, start sample, length)."""
    best = []
    max_period = MAX_PERIOD_S * sample_rate
    for a, (_, start_a, length_a) in enumerate(candidates):
        for b in range(a + 1, len(candidates)):
            start_b, length_b = candidates[b][1:]
            period = start_b - start_a
            if period > max_period:
                break
            if abs(length_b - length_a) > LENGTH_TOLERANCE * length_a:
                continue
            series = [candidates[a], candidates[b]]
            for later in range(b + 1, len(candidates)):
                _, start_c, length_c = candidates[later]
                expected = series[-1][1] + period
                if start_c > expected + PERIOD_TOLERANCE * period:
                    break
                if (
                    abs(start_c - expected) <= PERIOD_TOLERANCE * period
                    and abs(length_c - length_a) <= LENGTH_TOLERANCE * length_a
                ):
                    series.append(candidates[later])
            if (
                len(series) >= MIN_GAPS
                and _frames_match(series)
                and (
                    not best
                    or (series[-1][1] - series[0][1], len(series))
                    > (best[-1][1] - best[0][1], len(best))
                )
            ):
                best = series
    return best


def _frames_match(series):
    """Real frames all contain the same number of pulses. Noise does not."""
    sizes = Counter(later[0] - earlier[0] for earlier, later in zip(series, series[1:]))
    return sizes.most_common(1)[0][1] >= FRAME_MATCH * (len(series) - 1)


def extract_press(runs, sample_rate, idle_high):
    """Find the press and return its pulses, frame end offsets and period in ms."""
    if len(runs) < 2:
        raise ValueError(
            "the line never changed, so no signal reached the analyser. "
            "Check the receiver power, the DATA wire to D0 and that the remote is in range"
        )

    min_gap = MIN_GAP_US * sample_rate / 1_000_000
    candidates, position = [], 0
    for index, (high, length) in enumerate(runs):
        if high == idle_high and length >= min_gap:
            candidates.append((index, position, length))
        position += length
    series = find_repeating_gaps(candidates, sample_rate)
    if not series:
        raise ValueError(
            "no repeating signal found in the capture. Press and hold the button "
            "when prompted, close to the receiver"
        )

    # Keep the complete frames between the first and last gap. Anything before
    # or after is noise, or a frame cut short while the receiver locked on.
    start = series[0][0] + 1
    press = runs[start : series[-1][0]]
    pulses = [
        (high, (length * 1_000_000_000 + sample_rate // 2) // sample_rate)
        for high, length in press
    ]
    frame_ends = [index - start for index, _, _ in series[1:]]
    period_ms = (series[-1][1] - series[0][1]) / len(frame_ends) * 1000 / sample_rate
    return pulses, frame_ends, period_ms


def _waveforms_match(first, second):
    return len(first) == len(second) and all(
        level == other_level
        and abs(duration - other_duration)
        <= min(duration, other_duration) * FRAME_TIMING_TOLERANCE
        for (level, duration), (other_level, other_duration) in zip(first, second)
    )


def shorten_replay(pulses, frame_ends, max_frames):
    """Trim only the main run of matching frames, preserving other frames and gaps."""
    if not max_frames or len(frame_ends) <= max_frames:
        return pulses, len(frame_ends)

    best_start, best_count = 0, 0
    pulse_start, run_start = 0, 0
    reference = pulses[: frame_ends[0]]
    for index, pulse_end in enumerate(frame_ends):
        frame = pulses[pulse_start:pulse_end]
        if not _waveforms_match(reference, frame):
            run_start, reference = index, frame
        count = index - run_start + 1
        if count > best_count:
            best_start, best_count = run_start, count
        pulse_start = pulse_end + 1

    if best_count <= max_frames or best_count * 2 <= len(frame_ends):
        return pulses, len(frame_ends)

    keep_end = frame_ends[best_start + max_frames - 1]
    run_end = frame_ends[best_start + best_count - 1]
    # Keep the original gap immediately before the next frame, if there is one.
    return pulses[:keep_end] + pulses[run_end:], len(
        frame_ends
    ) - best_count + max_frames


def read_pulses(path, sample_rate, idle_high, max_replay_frames):
    pulses, frame_ends, period_ms = extract_press(
        read_runs(path), sample_rate, idle_high
    )
    print(f"Found {len(frame_ends)} frames spaced about {period_ms:.1f} ms apart.")
    replay, replay_frames = shorten_replay(pulses, frame_ends, max_replay_frames)
    if replay_frames < len(frame_ends):
        print(f"Replay uses {replay_frames} frames after trimming repeats.")
    return replay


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


def count(prompt, default, minimum=1, maximum=100):
    while True:
        answer = input(f"{prompt} [{default}]: ").strip()
        if not answer:
            return default
        if (
            answer.isascii()
            and answer.isdecimal()
            and minimum <= int(answer) <= maximum
        ):
            return int(answer)
        print(f"Enter a whole number between {minimum} and {maximum}.")


def label(prompt, default):
    while True:
        answer = input(f"{prompt} [{default}]: ").strip() or default
        if slug(answer):
            return answer
        print("Include at least one ASCII letter or digit.")


def channel_labels(remote):
    default_width = 5 if output_path(remote).stem.lower() == "easyoneasyoff" else 0
    width = count(
        "DIP switches on the handset (0 for labelled channels)",
        default_width,
        minimum=0,
    )
    if not width:
        total = count("Channels", 5)
        return [label(f"Channel {i}", str(i)) for i in range(1, total + 1)]

    total = count(
        "How many DIP settings will you capture?",
        min(width, 5),
        maximum=min(100, 2**width),
    )
    settings = []
    for index in range(total):
        default = (
            ("0" * index + "1" + "0" * (width - index - 1)) if index < width else ""
        )
        hint = f" [{default}]" if default else ""
        while True:
            pattern = (
                input(
                    f"DIP code {index + 1} in switch order 1–{width} (1 = ON){hint}: "
                ).strip()
                or default
            )
            if (
                len(pattern) == width
                and set(pattern) <= {"0", "1"}
                and pattern not in settings
            ):
                settings.append(pattern)
                break
            print(f"Enter a unique {width}-digit binary code.")
    return settings


def capture(args, name, directory):
    # The time is part of every file name, so a redo or a failed attempt never overwrites an earlier one.
    stamped = f"{name}_{datetime.now():%H-%M-%S}"
    session = directory / f"{stamped}.sr"
    samples = directory / f"{stamped}.csv"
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
            samples, args.sample_rate, args.idle == "high", args.max_replay_frames
        )
    except ValueError as error:
        # Keep the raw capture so it can be opened in PulseView.
        kept = directory.parent / f"failed_{stamped}"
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
    parser.add_argument(
        "--max-replay-frames",
        type=int,
        default=DEFAULT_REPLAY_FRAMES,
        metavar="COUNT",
        help=f"keep this many frames from the main repeated run (default: {DEFAULT_REPLAY_FRAMES}, 0 keeps all)",
    )
    parser.add_argument("--idle", choices=("low", "high"), default="low")
    args = parser.parse_args()

    if args.sample_rate <= 0 or not 0 < args.hold <= 30:
        parser.error(
            "use a positive sample rate and a hold time between 0 and 30 seconds"
        )
    if args.max_replay_frames < 0:
        parser.error("--max-replay-frames must be zero or positive")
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
    channels = channel_labels(remote)
    group_count = count(
        "Button groups on the remote (each has its own ON/OFF buttons)", 4
    )
    button_count = count("Buttons per group", 2)
    groups = [
        label(f"Group {index}", chr(64 + index) if index <= 26 else f"G{index}")
        for index in range(1, group_count + 1)
    ]
    buttons = [
        label(f"Button {index}", {1: "ON", 2: "OFF"}.get(index, f"B{index}"))
        for index in range(1, button_count + 1)
    ]
    # Channel is the outer loop, so the channel only has to be switched once per set of buttons.
    plan = [
        (
            f"{group}/{channel} {button}",
            f"{slug(group)}_{slug(channel)}_{slug(button)}",
        )
        for channel in channels
        for group in groups
        for button in buttons
    ]
    if len({name for _, name in plan}) != len(plan):
        parser.error(
            "channel, group and button labels must produce distinct capture names."
        )

    output = output_path(remote)
    if output.exists():
        parser.error(f"{output} already exists. Choose a new plug type name.")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = args.output_dir / f"{output.stem}_{datetime.now():%Y-%m-%d_%H-%M-%S}"
    directory.mkdir()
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
            duration_ms = sum(duration for _, duration in pulses) / 1_000_000
            print(f"Captured {prompt} ({len(pulses)} pulses, {duration_ms:.3f} ms).")
            timing = describe_timing(pulses, args.idle == "high")
            if timing:
                print(format_timing(timing))
            if input("Enter to keep it, or r to redo it: ").strip().lower() == "r":
                continue
            captures.append((name, pulses))
            if timing:
                timings[name] = timing
            print(f"Saved {prompt}.")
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
