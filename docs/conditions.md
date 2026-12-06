# Conditions

Core v1.0 matrix (`C0`–`C3`):
- **C0** (`en`): English user / English policy / English tools.
- **C1** (`bn-user`): Bangla user / English policy / English tools.
- **C2** (`banglish-user`): Banglish (noisy) user / English policy / English tools.
- **C3** (`bn-full`): Bangla user / Bangla policy / Bangla tools.

Opt-in v2.0 stress conditions (`C4`–`C6`, inspect via `uv run banglatau conditions --extended`):
- **C4** (`bn-tools-only`): English user / English policy / Bangla tool schemas & descriptions.
- **C5** (`code-switch-heavy`): High-CMI intra-sentential Bangla+English+Banglish user turns with regional variants.
- **C6** (`asr-noisy-bangla`): Simulated Bangladeshi voice-to-text ASR noise (homophones, dropped punctuation, spoken numbers, false starts).
