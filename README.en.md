# game-de-ai

> Make the games AI helps you build a little less AI-flavored.

[![ci](https://github.com/y22t19053/game-de-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/y22t19053/game-de-ai/actions/workflows/ci.yml)
![node](https://img.shields.io/badge/node-%E2%89%A522-informational)
![license](https://img.shields.io/badge/license-MIT-blue)

An acceptance apparatus for "AI-assisted game development". Four parts:

| Path | What it is | What backs it |
|---|---|---|
| [`skills/`](skills/) | Eight operating specs the agent follows (Markdown, Chinese): scoping, audits, art/UI, copy, POV, promo posters, gold-master showcase, delivery | 15 iron rules, 3 tiers, A–H pipeline, R1–R12 anti-AI visual rules, 59 institutional archives |
| [`court/`](court/) | A delivery court: zero-dependency Node, every claim gets evidence, every ruling gets a reason | 20 case files, 53 evidence items, 468 hash-chained log entries, 33 tests |
| [`tools/`](tools/) | Cross-engine static doctor & audio/video truth gates (zero third-party Python deps) | `pitfall_doctor.py` (>650/1000L monoliths, silent WebGL→2D fallback, Godot autoload crash), `audio_truth_qc.py` (hum, pure-sine Oscillator fake foley, timer pulses), `copy_scan.py` (G01–G17) |
| [`docs/`](docs/) | The specs that connect them | why a court / multi-agent parallelism / evidence tiers / shipping gates |


### What's New in v1.0.0

- `tools/ship_gate.py`: Single-command deterministic ship gate chaining `pitfall_doctor.py`, optional 4-gate hygiene checks, and `--test-cmd` into SHA-256 hash-chained `SHIP_RECEIPTS.jsonl`.
- `tools/opensource_hygiene_gate.py`: Portable 4-gate repository auditor, RGBA-safe `strip-png`, and `8 MB` `slice-zip` packager.
- `skills/game-de-ai/scripts/shot.mjs --matrix`: Single-browser CDP multi-viewport (`1440x900`, `390x844`, `844x390` @ 2×) capture with WebGL silent-fallback hard assertions.
- `hooks/agent_guard.cpp`: Zero-dependency C++17 `PreToolUse`/`PostToolUse` safety, env-injection, and 2-Strike / `stepIdx` circuit-breaker hook (`AGENT_READONLY_DIRS`, `AGENT_MAX_STEPS`).

## The problem

AI made building games faster. It also made *sloppiness* faster. These sentences became cheap:

- "I looked at the screenshot, it's done." — that screenshot is six months old.
- "Tests are green, ship it." — green tests prove the tests cover what they cover.
- "It's on the store, finished." — being downloadable is not being playable.
- "The AI reviewer gave it 8/10." — the AI reviewer shares a base model with the AI author.

This repo adds no features. It does one thing: **turns those sentences into checkable facts.** "Done" needs a screenshot and a real run. "Fun" needs a human who played it. "Finished" needs someone who did not write the code to sign off against a checklist.

## 30 seconds

```bash
git clone https://github.com/y22t19053/game-de-ai && cd game-de-ai
npm test                                              # 33 tests (court + cross-engine arsenal)
node court/bin/court.mjs metrics show --root court
node court/bin/court.mjs audit verify --root court    # currently red — by design, see below
node court/bin/court.mjs case list --root court
python tools/pitfall_doctor.py .
```

Argument order is **group → action → options**: `case list --root court` works, `--root court case list` prints usage.
Groups: `case evidence brief dispute cross jury judge task precedent redteam cost audit metrics log`.

## What the court enforces

Not "an agent with a judge's title" — common-law adversarial procedure, Iceland's free-state distributed enforcement, and Zhang Juzheng's performance-ledger system, written as code that **rejects you**. Zero dependencies, one `src/court.mjs` plus a CLI.

Rules locked by tests (each test violates the rule first, then asserts the rejection):

- The proposal's author may not judge; neither may counsel — `JUDGE_IS_AUTHOR` / `JUDGE_IS_ADVOCATE`
- Nobody verifies their own deliverable — `SELF_VERIFICATION`
- Model inference may not be marked "independently verified" — `EVIDENCE_LAUNDERING`
- A ruling needs ≥20 characters of reasoning, and every argument must cite admitted evidence
- Each juror seals an independent file with a sha; flipping one character turns the audit red — `JURY_SEAL_BROKEN`
- Cross-project precedents are never binding; dead or overruled precedents cannot be cited
- A task needs a deadline and an acceptance criterion a third party can execute, or it cannot be dispatched
- A case cannot close with open tasks; an unrung case cannot dispatch work — `NO_RULING`

## Measured, not claimed

20 cases (8 major / 10 ordinary / 2 high-risk), 53 evidence items, 31 cross-examination rounds, 65 jury ballots, 22 tasks, 43 recorded defects, 468 hash-chained log entries.

**`audit verify` is red right now**: 75 problems = 11 tasks whose evidence file is gone (it lived in the author's private directory, not shipped here) + 9 overdue tasks + 55 late initial rulings (recorded after the briefs were filed). That is not a bug. The institution records "you did not do it on time" and "the thing you cited is gone" instead of hiding them; overdue is logged, not auto-collected. **An auditor that is always green is worth nothing.**

Red team: 23 attacks, 21 blocked. The two that get through are documented and intentionally not fixed:

- **A4 — win by sheer volume**: no word cap at the discipline layer; 800 words making one point still passes the gate (known weakness I-01)
- **A11 — batch-filing turns the gate green**: the gate protects provenance, not convergence (design boundary acknowledged in ruling C-001)

Weaknesses belong in the docs, not in a post-mortem.

## Limits (up front)

- "Independence" only means independent context + different input packet. Judges on the same base model are partly independent.
- A jury of 5 is not a statistical guarantee. It is one more pair of eyes.
- Token cost is not instrumented. `"tokens": "unavailable"` is the honest value; we do not invent one.
- Overdue tasks are logged, not notified. No cross-case dependencies, no concurrent-writer tests.

## The skills

Eight Markdown specs, ordered by project lifecycle: `prompt-contract` (turn a vague ask into a 9-field task brief) · `project-audit` (read-only "docs vs reality" diff + `<=650`-line monolith & 2-Strike checks) · `game-de-ai` (art direction → Diegetic UI spec → assets → implementation → real screenshots) · `poster-brief` (promo art from a 4-line brief) · `voice-deai` (de-AI the player-facing copy) · `pov-guard` (nobody knows what they cannot know) · `goldmaster-showcase` (dual-layer debug/cheat lockdown with `SHA-256` seal + zero-pollution `tools/` 1080p store screenshots & 2-min+ gameplay video pipeline) · `delivery-gate` (four external-reality questions + `20–35s` gameplay audio/video truth proof before you say "done").

Install: drop a skill directory into your agent's skills dir (`~/.dsh/skills/` for DeepSeek Harness, `.claude/skills/` for Claude Code). The skills rely on discipline; `court/` and `tools/` are the enforced version — **skills ask, the court and deterministic gates refuse**.

## Docs

- [`docs/WHY.md`](docs/WHY.md) — why a court instead of a checklist
- [`docs/MULTI_AGENT.md`](docs/MULTI_AGENT.md) — several agents editing one game project without stepping on each other
- [`docs/EVIDENCE_TIERS.md`](docs/EVIDENCE_TIERS.md) — mechanical / human / release evidence must not be mixed
- [`docs/GATES.md`](docs/GATES.md) — merge, export, and submission gates

## License

MIT, see [LICENSE](LICENSE). `skills/game-de-ai/references/impeccable/` is adapted from [pbakaus/impeccable](https://github.com/pbakaus/impeccable) (Apache-2.0, modified), see [THIRD_PARTY.md](THIRD_PARTY.md).

Project names in the case files (roll-cut-die, 1-6, bistro-rush, diceverse …) are the author's own games, kept as real case files — not demo data.
