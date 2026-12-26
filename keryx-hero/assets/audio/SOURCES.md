# Keryx Hero audio sources

## Current production state

No third-party audio files are currently used. The only sound in the cover is a
WebAudio-synthesized low-volume babbling stream:

- pink noise buffer generated at runtime;
- high-pass filter at 480 Hz to remove river-like low rumble;
- band-pass layers at ~1250 Hz and ~3100 Hz;
- two slow gain LFOs and randomized short droplet “bubbles”;
- master gate controlled by Sound / Pause / visibility / focus.

This is original procedural audio created for this project. No attribution or
license is required. There are no downloaded recordings, no Kerk chirp/ding
files, and no continuous ambient bird files in the build.

## Future Kerk event audio (not enabled now)

The current product decision is to keep the cover scene-only (no Kerk and no
code fish), so Kerk event sounds are intentionally not wired. If the dynamic
Kerk is restored later, these short files are the recommended drop-in names:

- `assets/audio/kerk-chirp.ogg` — short bright kingfisher-like chirp, 0.4–0.8 s
- `assets/audio/water-drop.ogg` — single water drop, 0.15–0.35 s
- `assets/audio/splash.ogg` — small tap/splash, 0.25–0.6 s
- `assets/audio/ding.ogg` — soft bell/ding, 0.2–0.5 s
- `assets/audio/wing.ogg` — very light wing/air swish, 0.2–0.4 s
- `assets/audio/dive-whoosh.ogg` — light dive wind sweep, 0.3–0.6 s

Use only CC0 / public-domain / commercially usable royalty-free files, or
record/generate them. Record the source URL and license here when added. Keep
each file short and compressed (<100 KB recommended).

Current `audioAssets` paths in `keryx-hero-25d.js` are empty, so the synthesized
fallback is what runs. Replacing them is optional and would require wiring the
selected event triggers back into `_playBirdCall`, `_playTone` and the idle/dive
state hooks.
