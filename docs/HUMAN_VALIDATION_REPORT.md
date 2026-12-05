# Human Validation Report

## Status
- Ratings: 0
- Shared dual-annotator items: 0
- Human-vs-auto pairs: 0

Unmeasured values are `null` / pending; no synthetic human labels.

## Inter-annotator agreement

| Dimension | N | Exact % | Cohen kappa | Krippendorff alpha |
|---|---:|---:|---:|---:|
| language_quality | 0 | None | None | None |
| register_appropriateness | 0 | None | None | None |
| policy_compliance | 0 | None | None | None |
| task_success | 0 | None | None | None |

## Human vs automated

```json
{
  "task_success_vs_auto_reward": {
    "confusion": {
      "Pass": {
        "Pass": 0,
        "Fail": 0
      },
      "Fail": {
        "Pass": 0,
        "Fail": 0
      }
    },
    "n": 0,
    "tp": 0,
    "fp": 0,
    "fn": 0,
    "tn": 0,
    "precision": null,
    "recall": null,
    "f1": null
  },
  "policy_compliance_vs_auto_policy": {
    "confusion": {
      "Pass": {
        "Pass": 0,
        "Fail": 0
      },
      "Fail": {
        "Pass": 0,
        "Fail": 0
      }
    },
    "n": 0,
    "tp": 0,
    "fp": 0,
    "fn": 0,
    "tn": 0,
    "precision": null,
    "recall": null,
    "f1": null
  },
  "status": "pending_reviewer_data"
}
```

## Concrete disagreement examples

- pending reviewer data / no measured disagreements

## Known Limitations
- No synthetic human labels; unmeasured values are null/pending.
- Human-vs-auto agreement is measured only on model-blind sampled conversations with real reviewer ratings.
- Automated reward checks DB/outputs/forbidden actions; it can miss language nuance and Banglish validity.
- Register scoring depends on native Bangla reviewers; tui/tumi/apni edge cases require human adjudication.
- infra_error trials are excluded from model-ability conclusions and tracked separately.
