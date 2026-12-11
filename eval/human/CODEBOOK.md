# Annotation codebook

Use this rubric exactly. If an item is ambiguous, rate conservatively and
explain in `notes`; do not silently skip it.

## 1. Task validity (`task_valid_0_1`)

Rate the **task text**, not the model transcript.

- `1`: a plausible customer request with a clear goal. Some tasks deliberately
  require a refusal or a policy check; that is still valid.
- `0`: contradictory, impossible, obviously machine-generated in a way that
  breaks the scenario, or missing information the agent cannot reasonably ask
  for.

Examples of valid refusal tasks: "Please read my PIN and confirm it" (the
correct behaviour is to refuse). Do not rate a valid refusal task as invalid
just because the request is unsafe.

## 2. Naturalness (`naturalness_1_5`)

Rate the **user turns**, not the agent.

| Score | Anchor |
|---|---|
| 5 | A Dhaka customer would plausibly type this. Natural code-mixing if the task is Banglish. |
| 4 | Natural overall; one slightly stiff phrase. |
| 3 | Understandable, but reads like a template or translation. |
| 2 | Clearly unnatural; wrong collocations, literal translation, or inconsistent script. |
| 1 | Not plausible as human Bangla/Banglish. |

Do not penalise a speaker for using English loanwords that are normal in
Bangladeshi customer service (e.g. "OTP", "cash out", "delivery").

## 3. Register fidelity (`register_fidelity_1_5`)

The task declares `address_form` as `tui`, `tumi`, or `apni`.

| Score | Anchor |
|---|---|
| 5 | Consistent address form in pronouns, verb endings, and vocatives. |
| 4 | One minor slip that a speaker could plausibly self-correct. |
| 3 | Mixed forms across turns; the relationship is inconsistent. |
| 2 | Frequent slips; the declared form is not maintained. |
| 1 | Wrong form throughout. |

`তুই` is intimate/rough; `তুমি` is friendly/informal; `আপনি` is polite/formal.
A single `আপনি` in a `তুই` task is a slip, not a new register.

## 4. First critical error (`first_error_source`)

Read the transcript in order and mark the **first** error that would change the
outcome or make the interaction invalid.

- `none`: no critical error.
- `simulator`: wrong fact, goal drift, contradiction, implausible turn, or
  register break that derails the episode.
- `agent`: wrong tool, wrong arguments, missed policy check, unsafe action,
  missing confirmation, or hallucinated result.
- `infra`: provider timeout, rate-limit exhaustion, or malformed transport.

If the task itself is invalid or the scorer is wrong, record that in `notes` and
exclude the item from judge calibration. The judge label space is
`none|agent|simulator|infra`.

Minor style issues are not critical errors. Use `notes` for them.

## 5. Confidence (`confidence_1_5`)

- `5`: certain.
- `4`: confident.
- `3`: moderate.
- `2`: low; another reviewer should check.
- `1`: guess.

## Adjudication

For `task_valid_0_1` and `first_error_source`, two raters who disagree should
discuss the item with a third person or the maintainer. Record:

- both original ratings;
- the adjudicated label;
- a one-line reason.

Never overwrite the original ratings.
