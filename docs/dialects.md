# Regional dialect packs & acoustic profiles (`v8.0`)

`banglatau/realism/dialects.py` provides four phrasing packs (`bn-dhaka`, `bn-ctg`, `bn-syl`,
`bn-regional`) and four telephony acoustic profiles (`street-rickshaw`, `heavy-traffic`,
`gsm-dropout`, `speakerphone-echo`).

> [!WARNING]
> The dialect tables are **small synthetic approximations** meant for robustness testing. They are not
> linguistic references and have not been reviewed by native speakers. Do not cite them as
> descriptions of any dialect. Contributions and corrections from native speakers are welcome.

## Design rules

- Whole-token substitution only, deterministic, no randomness.
- Entity phrases (phone digits, TrxIDs, amounts, addresses) are never dialectized, so the ground truth
  of `eval/v8.0-duplex` stays exact.
- The packs live in a sibling module and do not touch `lexicon.py` or `engine.py`, so the frozen
  condition fingerprint (`sha256:175c6aaf...`) is unchanged.

## Usage

```python
from banglatau.realism.dialects import dialectize, ACOUSTIC_PROFILES, apply_acoustic_profile

dialectize("কী বলুন", "bn-syl")            # 'কিতা কইন'
apply_acoustic_profile(pcm, ACOUSTIC_PROFILES["gsm-dropout"], seed="task-id")
```

Each `v8.0` task records its `dialect_profile`; metrics are reported per dialect so gaps are visible.

## Regional Banglish lexicon (`v23`)

`DIALECT_LEXICON` adds five regional Banglish packs used by the v23 training and
OOD suites: `chittagonian`, `sylheti`, `noakhali`, `barishal`, and `rajshahi`.
It is separate from the `v8.0` packs above, so the frozen condition fingerprint
is untouched.

```python
from banglatau.realism.dialects import apply_dialect, DIALECT_LEXICON

apply_dialect("bhai amar koto taka ache", "chittagonian")  # 'bai ar hoto tiya ase'
sorted(DIALECT_LEXICON)  # 5 profiles
```

Rules, unchanged from the `v8.0` packs:

- whole-token, case-insensitive substitution, deterministic output;
- an unknown dialect raises `ValueError` instead of silently passing text through;
- digits, amounts, IDs, and phone numbers are never rewritten.

> [!WARNING]
> These tables are deliberately small synthetic approximations for robustness
> testing. They are **not** linguistic descriptions of Chittagonian, Sylheti,
> Noakhali, Barishal, or Rajshahi speech, and have not been reviewed by native
> speakers. Do not cite them as such.

