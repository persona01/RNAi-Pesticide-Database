# AI Acceptance Baseline

This baseline is used to validate whether the current AI assistant still behaves correctly after prompt, routing, or classification changes.

## Files

- `backend/scripts/ai_acceptance_cases.json`
  Stores the baseline question table and expected outcomes.
- `backend/scripts/verify_ai_acceptance.py`
  Runs the baseline against the current backend AI pipeline.

## What is checked

- `expected_intent`
- `expected_mode`
- expected UI routes
- expected route column
- expected search mode
- required SQL fragments
- required answer fragments for concept QA

## How to run

From the project root:

```bash
python backend/scripts/verify_ai_acceptance.py
```

The script requires:

- `DEEPSEEK_API_KEY` or `OPENAI_API_KEY`
- a runnable backend Python environment with project dependencies installed

## Suggested usage

- Run once before changing prompts or routing rules
- Run again after each AI routing or classification update
- Add a new case whenever a production misclassification is found
