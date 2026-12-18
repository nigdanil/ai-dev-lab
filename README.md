# AI Dev Lab — Autonomous Software Engineering

**An engineering case study in AI-assisted, staged software delivery.** From a constrained local LLM experiment to a complete containerized web application, with independent tests, traceable reviews, and human acceptance.

[Русская версия](README.ru.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Pull requests](https://github.com/nigdanil/ai-dev-lab/pulls?q=is%3Apr+is%3Amerged) · [CI runs](https://github.com/nigdanil/ai-dev-lab/actions)

## What this project demonstrates

- **AI engineering:** evaluate a local model on a real coding task, observe failure modes, and change the execution strategy instead of assuming a larger model will solve them.
- **Architecture and orchestration:** define a task contract, separate the architect/reviewer from the implementer, bind reviews and patches to an exact commit SHA, enforce file allowlists and bounded retries.
- **Software delivery:** GitHub Issues, PRs, CI, Docker sandbox, independent acceptance tests, staged development, owner-approved merges.
- **A working end-to-end product:** café storefront, account registration and login, catalog, cart, transactional orders, order history, and persisted PostgreSQL data.

The goal is to demonstrate the **engineering process**, not just generate a website.

## Two experiments, one repository

| Experiment | Implemented and verified |
| --- | --- |
| DEV-001 — local coding pilot | Qwen3.5-9B (GGUF Q4_K_M) via llama.cpp; minimal Go HTTP service; JSON-schema output adapter; controlled Docker tests; PR and SHA-bound review. |
| Architect patch executor | The cloud architect supplies an exact diff; the local runner validates, applies and tests it, without a second LLM rewriting the patch. |
| Coffee Shop MVP | Six stages from infrastructure through registration, catalog, orders, React UI and end-to-end regression. GitHub CI runs on each stage and the owner confirmed the local result. |
| Project tracking | Seven GitHub Issues and a native Projects board; a local gh CLI script syncs issue states. The personal Projects board may require separate access. |

### How the workflow evolved

```mermaid
flowchart TD
    Owner["Human owner: requirements and acceptance"] --> Architect["ChatGPT: architecture and stage contracts"]
    Architect --> Local["DEV-001: Qwen + local runner"]
    Local --> Sandbox["Independent Docker tests"]
    Sandbox -->|Pass| PR["GitHub pull request"]
    Architect -->|Exact patch| Executor["Deterministic patch executor"]
    Executor --> Sandbox
    Architect -->|Coffee MVP: cloud-authored stages| PR
    PR --> CI["GitHub Actions: independent checks"]
    CI --> Review["SHA-bound review"]
    Review -->|Changes needed| Architect
    Review -->|Accepted| OwnerMerge["Owner-authorized merge to main"]
    PR --> Tracking["Issues and Projects tracking"]
    OwnerMerge --> Compose["Local Docker Compose deployment"]
```

The local executor was initially tested on an NVIDIA GeForce RTX 3050 (8 GB VRAM), with a 16 GB RAM Windows machine. The 9B model could generate code, but several iterations failed independent checks. The thinking profile eventually produced a test-passing candidate; an architect-authored patch addressed review findings and passed the independent contract. We then used cloud-authored incremental changes for the café MVP. **The café was not generated autonomously by the local Qwen model.** No controlled cost or speed comparison with other LLMs was performed.

## Evidence and results

| Milestone | Evidence |
| --- | --- |
| First local model coding task | [PR #5 — Go service and review](https://github.com/nigdanil/ai-dev-lab/pull/5) |
| Deterministic patch application | [PR #6 — patch executor](https://github.com/nigdanil/ai-dev-lab/pull/6) |
| Six accepted café stages | [PR #14 — stage-by-stage reviews](https://github.com/nigdanil/ai-dev-lab/pull/14), [Coffee issues](https://github.com/nigdanil/ai-dev-lab/issues?q=COFFEE) |
| GitHub Projects synchronization | [PR #15 — project tracking](https://github.com/nigdanil/ai-dev-lab/pull/15) |
| Final integrated baseline | [Bootstrap checks](https://github.com/nigdanil/ai-dev-lab/actions/runs/50243325490), [Coffee integration](https://github.com/nigdanil/ai-dev-lab/actions/runs/50243325586) |

Baseline completion, 18 December 2026: **6/6 café stages accepted, 7/7 project issues closed, 8 implementation PRs merged, both final CI workflows successful.** The owner also built and checked the application locally. These are historical results for the tested commit [ff2a88d](https://github.com/nigdanil/ai-dev-lab/commit/ff2a88dca71758b52481f5112fa06818206f1958), not claims about every future revision.

## Run the café locally

Prerequisite: Docker Desktop (Windows/macOS) or Docker Engine with Docker Compose on Linux. No LLM server or cloud API key is required to run the café.

```bash
git clone https://github.com/nigdanil/ai-dev-lab.git
cd ai-dev-lab
docker compose -f coffee/compose.yaml up -d --build
```

Open **http://127.0.0.1:8082**.

```bash
docker compose -f coffee/compose.yaml ps
curl --fail --retry 20 --retry-connrefused --retry-delay 2 http://127.0.0.1:8082/api/healthz
```

Nginx serves the React/TypeScript/Vite frontend and proxies the Go API; PostgreSQL and the API are not directly published. A named volume preserves data during normal container recreation. Do not use `down -v` if you want to retain the database.

[Full café instructions, API contracts and limits (Russian)](coffee/README.md).

## Repository map

| Path | Purpose |
| --- | --- |
| `coffee/` | Complete demonstration product: frontend, Go/pgx API, SQL migrations, Compose, independent tests |
| `backend/` | First independent Go health service: DEV-001 |
| `orchestrator/` | Python model adapter, controlled runner and deterministic patch executor |
| `tasks/`, `sandbox/`, `tests/` | Task contracts and independent acceptance checks |
| `.github/workflows/` | CI: Bootstrap checks and Coffee integration |
| `scripts/coffee_projects.py` | Owner-specific, local GitHub Projects synchronization |
| `docs/` | Architecture, protocol, roadmap and operational instructions |

### Verify the lab

From the repository root with Python 3.11+:

```bash
python -m orchestrator validate
python -m orchestrator list
python -m unittest discover -s tests -p "test_*.py" -v
```

GitHub Actions also builds the isolated Go sandbox and the café stack, exercises HTTP/SQL contracts, runs Chromium desktop/mobile flows and checks persistence after full container recreation. Integration tests use a dedicated test database; do not run the test CI scenario against important data.

- [Architecture](docs/ARCHITECTURE.md)
- [Agent protocol](docs/AGENT_PROTOCOL.md)
- [Local runner and patch workflow](docs/LOCAL_RUN.md)
- [Roadmap and evidence](docs/ROADMAP.md)
- [Projects synchronization](docs/COFFEE_PROJECTS.md)

## Roles, scope and limitations

**Danil (project owner):** established the experiment, chose and operated the local hardware, made the architecture/workflow decisions with the assistant, authorized staged delivery and merges, and validated the final product locally.

**ChatGPT:** helped design the workflow, authored tasks, architecture, implementations, tests and patches, checked actual diffs and CI, and prepared documentation. **Qwen:** generated the DEV-001 candidate through the local runner. GitHub Actions performed independent automated verification.

This is a reproducible **learning and portfolio project**, not a production e-commerce system, a measured LLM benchmark, a general unattended agent platform or a security certification. The café only uses loopback HTTP; it has no real payments, email verification/recovery or production identity infrastructure. Production deployment would require further hardening, TLS, operational monitoring, backup and dependency controls. The general persistent task queue remains a future idea.

No automatic merge or production rollout is granted to the model. Changes are accepted by the owner after review and tests.
