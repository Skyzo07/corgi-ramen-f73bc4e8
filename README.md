# Corgi Astronaut Slurping Ramen in Zero Gravity

A cheerful corgi in a tiny astronaut suit floats beside a porthole window
overlooking Earth, slurping instant ramen with chopsticks — while an escaped
noodle orbits its helmet like Saturn's ring, a narutomaki riding along as a
tiny planet. Broth droplets, a fried egg, green onions and a shrimp drift
around the cabin.

`main.py` is a pure-stdlib procedural illustration (no PIL/numpy): a small
span rasterizer draws the scene at 2x supersampling, box-downsamples to
1024x1024, and writes `/output/entry.png` via `zlib`/`struct`. Deterministic,
runs in a few seconds.

Run: `python3 main.py`
