# AGENTS.md

Rules for coding agents (including the Strands Factory bot) working in this repository.

## What this repo is

Heal or Halt: a Strands agent that decides whether a broken Playwright UI test may be healed
(locator renamed or moved) or must halt (real bug, broken environment, broken test). Strands
Decider 2B makes the call locally; Amazon Nova on Bedrock writes the fix or the issue; plain code
verifies. The default branch is `publish`, not `main`.

## Layout

- `hoh/`: the agent and CLI (`agent.py` is `heal_or_halt()`, `cli.py` is `python -m hoh`)
- `patterns/policy-can-heal/`: the reusable Decider `InterventionHandler`
- `demo-app/`: the SplitPay practice app the tests drive
- `tests/`: unit, gate, policy-band, CLI and Playwright end-to-end tests
- `eval/`, `results/`: evaluation cases and published numbers. Do not edit `results/` by hand;
  every number there comes from a `make` target.
- `examples/todomvc/`: the real-repo run
- `tools/`, `blog/`, `docs/`, `spike/`: scripts, article and notes

## Set up and test (Linux, no model, no AWS)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium        # add --with-deps only where you have root
git config --global user.email "agent@example.com"; git config --global user.name "agent"   # test_cli makes git repos
python -m pytest -o addopts="-q"
```

All 33 tests should pass. `pytest.ini` sets `--browser-channel chrome` for macOS; Google Chrome has
no Linux arm64 build, so on Linux override it with `-o addopts="-q"` as above (Playwright's
bundled Chromium is used instead).

## The Decider model

The agent's heal/halt call comes from Strands Decider 2B (`models/v1-2610`, about 4.5 GB), served
by `strands-decider serve` on `127.0.0.1:8099` (`make serve`, MLX on Apple silicon). The test suite
does not need it: Decider and Bedrock calls are replaced by fakes, so `pytest` checks the plain-code
parts (gate, policy bands, collector, CLI, backend request shape, Playwright app tests).

- A change to `patterns/policy-can-heal/handler.py`, `hoh/agent.py` gate logic, or the collector
  must keep `pytest` green and add a test that fails without the change.
- A change to the Decider questions (`patterns/policy-can-heal/question.json`) or thresholds needs
  a re-run of `make monkey eval` on a machine with the model. Say so in the pull request; do not
  change them without that evidence.
- Without Apple silicon the same model can serve on CPU with
  `strands-decider serve StrandsAgents/strands-decider-2B-qwen3.5-v1-2610 --device cpu` (slower).

## Do not run

- `make setup`, `make serve`: they download the ~4 GB Decider model and start an MLX server that
  needs Apple silicon.
- `make smoke`, `make eval`, `make agent`, `make scorecard`, `make demo`, `make todomvc`,
  `make video`, `make redteam`: they need the local Decider server and/or AWS Bedrock, and some
  overwrite `results/`.
- Tests marked `live`.

## Rules

- The gate must treat pytest's exit code as the truth: a setup or collection error is red, never
  green (issue #1).
- Keep the core promise: the agent must never heal a failure it cannot verify. Do not weaken the
  gate in `tests/test_gate.py`, the thresholds in `patterns/policy-can-heal/`, or any test
  assertion to make a change pass.
- Every behaviour change needs a test that fails without the change.
- Keep the pinned versions in `requirements.txt` and `requirements-lock-decider.txt` unless the
  task is a dependency update.
- Servers bind `127.0.0.1` only.
- Never commit secrets, AWS credentials, model weights, `.venv/`, or `playground/`.
- Open a pull request against `publish`; a maintainer (@logesh4v) reviews and merges.
