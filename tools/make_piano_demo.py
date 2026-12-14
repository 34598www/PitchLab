"""Compose an original piano piece ("PitchLab Prelude") and write a GS-compatible MIDI.

No third-party melody is used: every note below is original.
Run:  python tools/make_piano_demo.py [out.mid]
"""
from __future__ import annotations

import os
import random
import sys

from mido import Message, MetaMessage, MidiFile, MidiTrack, bpm2tempo

TPB = 480
NAME = "PitchLab Prelude"

# ---------------------------------------------------------------- helpers
NOTE_PC = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def n(name: str) -> int:
    """'F#5' -> MIDI number (C4 = 60)."""
    pc = name[:-1]
    octave = int(name[-1])
    return 12 * (octave + 1) + NOTE_PC[pc]


def add_note(events, start_beat, note, dur, vel, ch=0):
    events.append((start_beat * TPB, 4, Message("note_on", note=note, velocity=vel, channel=ch, time=0)))
    events.append(((start_beat + dur) * TPB, 3, Message("note_off", note=note, velocity=0, channel=ch, time=0)))


# ---------------------------------------------------------------- music
# chord voicings for the left hand: (root midi, 'maj'/'min')
CHORDS = {
    "D": (n("D2"), "maj"),
    "A": (n("A2"), "maj"),
    "Bm": (n("B2"), "min"),
    "G": (n("G2"), "maj"),
    "Em": (n("E2"), "min"),
}

# 32 bars: intro 4 + A 8 + B 8 + A' 8 + outro 4
PROGRESSION = (
    ["D", "G", "Bm", "A"]
    + ["D", "A", "Bm", "G", "D", "G", "A", "D"]
    + ["Bm", "G", "D", "A", "Bm", "G", "Em", "A"]
    + ["D", "A", "Bm", "G", "D", "G", "A", "D"]
    + ["G", "A", "D", "D"]
)

# right hand melodies, one list per bar: (note, beats)
THEME_A = [
    [("F#5", 1), ("A5", 1), ("D6", 1.5), ("A5", 0.5)],
    [("E5", 1), ("A5", 1), ("C#6", 1), ("B5", 1)],
    [("D5", 0.5), ("F#5", 0.5), ("B5", 1), ("D6", 1), ("C#6", 0.5), ("B5", 0.5)],
    [("B5", 0.5), ("G5", 0.5), ("D6", 1), ("B5", 1), ("G5", 1)],
    [("A5", 0.5), ("F#5", 0.5), ("D5", 1), ("F#5", 1), ("A5", 1)],
    [("G5", 0.5), ("B5", 0.5), ("D6", 1), ("E6", 0.5), ("D6", 0.5), ("B5", 1)],
    [("A5", 1), ("C#6", 1), ("E6", 1), ("D6", 0.5), ("C#6", 0.5)],
    [("D6", 2), ("F#5", 1), ("A5", 1)],
]

THEME_B = [
    [("F#5", 0.5), ("B5", 0.5), ("D6", 2), ("C#6", 0.5), ("B5", 0.5)],
    [("G5", 0.5), ("B5", 0.5), ("D6", 1.5), ("E6", 0.5), ("D6", 1)],
    [("A5", 0.5), ("D6", 0.5), ("F#6", 1.5), ("E6", 0.5), ("D6", 1)],
    [("C#6", 1), ("B5", 0.5), ("A5", 0.5), ("E5", 2)],
    [("F#5", 0.5), ("B5", 0.5), ("D6", 1), ("E6", 0.5), ("D6", 0.5), ("B5", 1)],
    [("G5", 0.5), ("B5", 0.5), ("D6", 1), ("B5", 0.5), ("A5", 0.5), ("G5", 1)],
    [("E5", 0.5), ("G5", 0.5), ("B5", 1.5), ("A5", 0.5), ("G5", 1)],
    [("A5", 1), ("B5", 1), ("C#6", 1), ("D6", 1)],
]

OUTRO = [
    [("B5", 1.5), ("D6", 1.5), ("B5", 1)],
    [("A5", 1.5), ("C#6", 1.5), ("E6", 1)],
    [("F#5", 1), ("A5", 1), ("D6", 2)],
    [],  # final rolled chord, written separately
]


def build_events():
    events = []
    rng = random.Random(42)
    total_bars = len(PROGRESSION)

    for bar, chord_name in enumerate(PROGRESSION):
        start = bar * 4.0
        root, quality = CHORDS[chord_name]
        third = 4 if quality == "maj" else 3
        tones = [0, 7, 12, 12 + third, 19, 12 + third, 12, 7]

        # ---- left hand: eighth-note arpeggio ---------------------------------
        for i, off in enumerate(tones):
            beat = start + i * 0.5
            vel = (50 if i in (0, 4) else 42) + rng.randint(-3, 3)
            if bar in (28, 29, 30, 31):        # outro: softer
                vel -= 8
            add_note(events, beat, root + off, 0.48, max(20, vel))

        # occasional low octave doubling for the A' section
        if 20 <= bar < 28:
            add_note(events, start, root - 12, 3.9, 44)

    def place_melody(bars_offset, phrase, base_vel, octave_double=False, harmony=False):
        for i, bar_notes in enumerate(phrase):
            start = (bars_offset + i) * 4.0
            beat = start
            for idx, (note_name, beats) in enumerate(bar_notes):
                pitch = n(note_name)
                vel = base_vel + (8 if idx == 0 else 0) + rng.randint(-3, 3)
                add_note(events, beat, pitch, beats * 0.95, min(110, vel))
                if octave_double and pitch >= n("D5") and idx != len(bar_notes) - 1:
                    add_note(events, beat, pitch - 12, beats * 0.95, int(vel * 0.55))
                if harmony and idx == 0 and i % 2 == 0:
                    add_note(events, beat, pitch - (3 if pitch % 12 in (2, 4, 7, 9, 11) else 4) + 0,
                             beats * 0.95, int(vel * 0.45))
                beat += beats

    place_melody(4, THEME_A, 82)                       # A
    place_melody(12, THEME_B, 88, harmony=True)        # B
    place_melody(20, THEME_A, 92, octave_double=True)  # A'
    place_melody(28, OUTRO[:3], 74)                    # outro melody

    # final rolled D major chord at bar 32 (beat 124)
    for k, pitch in enumerate([n("D3"), n("D4"), n("F#4"), n("A4"), n("D5")]):
        add_note(events, 124 + k * 0.06, pitch, 3.4, 62 - k * 2)

    # ---- sustain pedal: lift at every bar line, press again just after ----
    for bar in range(total_bars):
        t = bar * 4.0 * TPB
        events.append((t, 2, Message("control_change", control=64, value=0, channel=0, time=0)))
        events.append((t + 8, 2, Message("control_change", control=64, value=127, channel=0, time=0)))
    events.append(((total_bars * 4.0 + 1.0) * TPB, 2, Message("control_change", control=64, value=0, channel=0, time=0)))

    return events


def write_midi(path: str):
    mid = MidiFile(ticks_per_beat=TPB)
    meta = MidiTrack()
    mid.tracks.append(meta)
    meta.append(MetaMessage("track_name", name=NAME, time=0))
    meta.append(MetaMessage("set_tempo", tempo=bpm2tempo(76), time=0))
    # GS reset (SC-88 Pro), then GM/GS-ish volume/pan/reverb defaults
    meta.append(Message("sysex", data=[0x41, 0x10, 0x42, 0x12, 0x40, 0x00, 0x7F, 0x00, 0x41], time=0))
    meta.append(Message("control_change", control=7, value=104, channel=0, time=0))
    meta.append(Message("control_change", control=10, value=64, channel=0, time=0))
    meta.append(Message("control_change", control=91, value=42, channel=0, time=0))
    meta.append(Message("control_change", control=93, value=6, channel=0, time=0))
    meta.append(Message("program_change", program=0, channel=0, time=0))  # Acoustic Grand Piano

    # tempo map: gentle ritardando in the outro (bars 29-32)
    prev_beat = 0
    for beat, bpm in ((112, 74), (116, 68), (120, 62), (124, 56), (126, 50)):
        meta.append(MetaMessage("set_tempo", tempo=bpm2tempo(bpm), time=int((beat - prev_beat) * TPB)))
        prev_beat = beat

    events = build_events()
    events.sort(key=lambda e: (e[0], e[1]))
    track = MidiTrack()
    mid.tracks.append(track)
    last_tick = 0
    for abs_tick_f, _order, msg in events:
        tick = int(round(abs_tick_f))
        delta = max(0, tick - last_tick)
        last_tick = tick
        track.append(msg.copy(time=delta))
    track.append(MetaMessage("end_of_track", time=TPB))

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    mid.save(path)
    return mid.length


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(root, "demo", "pitchlab_prelude.mid")
    length = write_midi(out)
    print(f"wrote {out}  (about {length:.1f}s)")
