# Capture RF remote timings

Use a receiver that matches the remote’s frequency (433 MHz for this project). With the receiver powered off, connect its **GND** to analyser **GND** and its **DATA** output to **CH0** (sigrok’s `D0`). Check the receiver’s pinout, supply voltage and DATA level before powering it. Use a level shifter if the DATA voltage exceeds the analyser’s input rating. Keep the mains plug closed.

## Hardware

To scan the frequency that the plug uses, five bits of equipment are needed:

- Logic Analyser - Required for seeing the signals Transmitted by the Remote
- 433MHz Receiver - Required to receive the On, Off signals from the remote
- RF Plugs Remote - Required to send the On, Off Signals
- Some form of power source (Raspberry Pi, Bench Power Supply)
- Laptop- Required to View the Logic Analyser Signals

The diagram below describes visually how the monitoring system should be set up:

![Scanning System Diagram](./rf-scanning-architecture.drawio.svg)

## Capturing

On macOS, install uv and sigrok once, then run the scanner from the repository root.

```sh
brew install uv sigrok-cli
uv run --locked --project rf_scanner rf-capture
```

The scanner records a three-second button hold and saves up to ten frames from
the main run of repeats in the replay YAML. It keeps distinct frames, including
any ending sequence, with their original timings. Add `--max-replay-frames 5`
to keep five frames from that run, or `--max-replay-frames 0` to save the full press.

### Walkthrough: one switch pattern, eight captures

Suppose you want to record A–D ON/OFF with all five switches ON. Answer the setup prompts in this order.

| Scanner prompt                          | Answer for this session                                                                                                                               |
|-----------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| Plug type                               | Enter `EasyOnEasyOffTest` to create a fresh YAML file. The repository already contains `EasyOnEasyOff.yaml`, and the scanner requires a new filename. |
| DIP switches on the handset             | Enter `5`, the number of physical switches. For a handset with labelled channels, enter `0` and follow the channel prompts.                           |
| How many DIP settings will you capture? | Enter **`1`**. The switches will stay in one arrangement for all eight button presses.                                                                |
| DIP code 1 in switch order 1–5          | Enter **`11111`**. Each digit is one switch, with `1` for ON. Keep leading zeros when entering a pattern such as `01000`.                             |
| Button groups, then buttons per group   | Accept `4` groups and `2` buttons per group.                                                                                                          |
| Group names, then button names          | Press Enter at each prompt to accept A, B, C, D, then ON and OFF.                                                                                     |

If you plan to capture **two arrangements**, such as `10000` followed by `01000`, enter **`2`** at the settings prompt and supply both codes. With the same four button pairs, the scanner will prompt for eight presses per arrangement, 16 in total.

Set the handset switches to match the first prompt, for example **[1/8] A/11111 ON**. Press **Enter** to arm, hold **A ON** at **PRESS AND HOLD**, then let go at **RELEASE** (three seconds by default). Press **Enter** to keep the capture or **r** to repeat it. The scanner works through each button for the current pattern before prompting for the next pattern. Switch the handset when the displayed code changes.

```mermaid
flowchart TD
    setup["Enter plug type, switch patterns or channel labels, and buttons"]
    setup --> select["Set handset to the displayed pattern or channel"]
    select --> arm["Press Enter to arm the indicated button"]
    arm --> press["Hold the button when prompted, then release"]
    press --> review{"Keep this capture?"}
    review -->|Redo or capture failed| arm
    review -->|Keep| buttons{"More buttons for this setting?"}
    buttons -->|Yes| arm
    buttons -->|No| settings{"Another setting?"}
    settings -->|Yes| select
    settings -->|No| save["Write the plug YAML"]
```

If the analyser uses a different input name, pass `--input`. If the receiver idles high, pass `--idle high`. If sigrok reports missing firmware for the Hobby Components analyser, extract the prebuilt firmware and point `SIGROK_FIRMWARE_DIR` at that folder. [sigrok firmware downloads](https://sigrok.org/wiki/Downloads)

## Reading the completed YAML

The walkthrough produces `rf_transmitter/plug_codes/EasyOnEasyOffTest.yaml` after you keep all eight captures. The raw sigrok sessions and CSVs are stored separately under `captures/`.

The excerpt below shows the first two pulses of one command from the [existing EasyOnEasyOff recording](../rf_transmitter/plug_codes/EasyOnEasyOff.yaml).

```yaml
plug: "EasyOnEasyOff"
idle_high: false
codes:
  "a_10000_on":
    - [true, 303000]
    - [false, 999000]
    # Remaining pulses omitted
```

- `plug` names the plug type. `idle_high: false` means the output returns low after a command.
- `codes` holds the waveforms used for replay. The key `a_10000_on` means group A, switch 1 ON, button ON. The first two pulses drive the output high for 303 µs and low for 999 µs. Durations in the file are in **nanoseconds**.
- When decoding succeeds, `timing` summarises the short pulse, long pulse, and frame gap in **microseconds**, plus the pulses per frame. `frames` gives a decoded bit string for each command the scanner could interpret.
