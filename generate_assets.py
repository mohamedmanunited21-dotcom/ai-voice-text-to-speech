"""Produce original algorithmic textures: no samples from third-party recordings.

Usage: python scripts/generate_assets.py
The audio is deliberately simple and is not marketed as professional music.
"""
from pathlib import Path
import math
import os
import random
import struct
import wave

RATE = 16000
DURATION = 9
OUT = Path(os.environ.get("ASSET_DIR") or Path(__file__).resolve().parent.parent / "backend" / "assets")
OUT.mkdir(parents=True, exist_ok=True)


def save(name, samples):
    destination = OUT / name
    with wave.open(str(destination), "wb") as wav:
        wav.setnchannels(1)
        wav.setframerate(RATE)
        wav.setsampwidth(2)
        # fades avoid discontinuity when looping
        data = []
        for i, sample in enumerate(samples):
            fade = min(1, i/(RATE*.15), (len(samples)-i-1)/(RATE*.15))
            scaled = int(max(-.99, min(.99, sample * max(0, fade))) * 32000)
            data.append(struct.pack("<h", scaled))
        wav.writeframes(b"".join(data))
    print(name, destination.stat().st_size)


def music(kind):
    if kind == "ambient":
        chords = [[174.61, 220.00, 261.63], [164.81, 196.00, 261.63], [146.83, 174.61, 220.0]]
    else:
        chords = [[261.63, 329.63, 392], [293.66, 369.99, 440], [329.63, 392, 493.88]]
    result = []
    for i in range(RATE * DURATION):
        t = i / RATE
        chord = chords[int(t/3) % 3]
        envelope = .5 + .5 * math.sin(2 * math.pi * (t % 3)/6)
        signal = sum(math.sin(2*math.pi*note*t + .1*math.sin(.27*t)) + .13*math.sin(2*math.pi*note*2*t) for note in chord)/3
        result.append(signal * .29 * envelope)
    return result


def wind():
    r = random.Random(2026)
    slow = 0
    result = []
    for i in range(RATE*DURATION):
        t = i / RATE
        slow = slow*.994 + r.uniform(-1,1)*.006
        result.append(slow * (.32 + .22*math.sin(.8*t)))
    return result


def rain():
    r = random.Random(19)
    result = []
    prev = 0
    for i in range(RATE*DURATION):
        x = r.uniform(-1,1)
        # high-frequency texture with a very slight changing envelope
        result.append((x-prev*.45)*(.08+.02*math.sin(i/RATE*2.2)))
        prev = x
    return result


def birds():
    r = random.Random(77)
    chirps = [(1.0, .23, 830), (2.2, .29, 1040), (4.2, .25, 710), (6.1, .35, 940), (7.4, .19, 1180)]
    result = []
    for i in range(RATE*DURATION):
        t = i/RATE
        s = .008*r.uniform(-1,1)
        for start, dur, freq in chirps:
            u = t-start
            if 0 <= u < dur:
                envelope = math.sin(math.pi*u/dur)**2
                s += .20*envelope*math.sin(2*math.pi*(freq*u + 90*u*u/dur))
        result.append(s)
    return result


if __name__ == "__main__":
    save("music_ambient.wav", music("ambient"))
    save("music_hope.wav", music("hope"))
    save("wind.wav", wind())
    save("rain.wav", rain())
    save("birds.wav", birds())
