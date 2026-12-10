import unittest

from rf_capture import extract_press, shorten_replay


COMMAND = [(True, 300), (False, 900), (True, 900)]
PREAMBLE = [(True, 500), (False, 500), (True, 1_100)]
ENDING = [(True, 900), (False, 300), (True, 900)]


def waveforms(frames):
    pulses, frame_ends = [], []
    for index, frame in enumerate(frames):
        if index:
            pulses.append((False, 10_000 + index))
        pulses.extend(frame)
        frame_ends.append(len(pulses))
    return pulses, frame_ends


class ShortenReplayTests(unittest.TestCase):
    def test_keeps_five_repeats_and_the_original_ending_sequence(self):
        jittered = [(True, 305), (False, 895), (True, 900)]
        frames = [PREAMBLE] + [COMMAND, jittered] * 6 + [ENDING] * 4
        pulses, frame_ends = waveforms(frames)
        replay, count = shorten_replay(pulses, frame_ends, 5)

        self.assertEqual(count, 1 + 5 + 4)
        self.assertEqual(replay, pulses[: frame_ends[5]] + pulses[frame_ends[12] :])

    def test_preserves_a_press_without_a_dominant_run_of_matching_frames(self):
        pulses, frame_ends = waveforms([COMMAND, ENDING] * 6)
        self.assertEqual(shorten_replay(pulses, frame_ends, 1), (pulses, 12))

    def test_zero_keeps_all_frames(self):
        pulses, frame_ends = waveforms([COMMAND] * 12)
        self.assertEqual(shorten_replay(pulses, frame_ends, 0), (pulses, 12))

    def test_uses_the_frame_boundaries_detected_in_the_capture(self):
        gap = (False, 10_000)
        runs = [gap] + (COMMAND + [gap]) * 12 + ENDING + [gap]
        pulses, frame_ends, period_ms = extract_press(runs, 1_000_000, False)
        self.assertEqual(len(frame_ends), 13)
        self.assertAlmostEqual(period_ms, 12.1)
        self.assertEqual(frame_ends[-1], len(pulses))

        replay, count = shorten_replay(pulses, frame_ends, 5)
        expected_runs = (COMMAND + [gap]) * 5 + ENDING
        self.assertEqual(count, 6)
        self.assertEqual(replay, [(level, us * 1_000) for level, us in expected_runs])
