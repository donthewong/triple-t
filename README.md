# EIC TraceGraph — a Multi-Agent Reviewer for the EIC Requirements Database

**AI Jam · GENESIS Mission, Challenge 13 — Enhancing Particle Accelerators for Discovery**

> Can LLM-enabled systems-engineering tools help accelerator teams review
> requirements and verification plans — finding gaps, conflicts, unsafe
> assumptions, missing interfaces, and weak traceability between mission goals,
> subsystem requirements, and validation evidence?

The EIC requirements database ([eic.jlab.org/Requirements](https://eic.jlab.org/Requirements/))
is a **partial build-out** — not everything is specified to subsystem (C2) level
yet. So the job isn't just to grade what's there; it's to **organize the whole
thing** against the physics we actually want to do, and ask, for every
requirement:

> *"This requirement sounds OK — but how do we actually implement it? With what
> materials and instrumentation? Are we following our manuals? Is the data even
> going to answer the physics question?"*

**TraceGraph** does that with a small **team of LLM agents** grounded on the
**EIC White Paper**.

---

## The agent architecture (what the mentor asked for)

```
        ┌────────────────────────────────────────────────────────────┐
        │  ORCHESTRATOR  (lead systems-engineer agent)                │
        │  routes each requirement · runs the dialogue · writes verdict│
        └───────────────┬───────────────────────────────┬────────────┘
                        │                                │
          ┌─────────────▼─────────────┐    ┌─────────────▼──────────────┐
          │  VERIFIABLE AGENT          │◄──►│  THEORY AGENT               │
          │  what we HAVE — the DB     │ dlg │  what we WANT — White Paper │
          │  • General  expert         │    │  + live web/paper search    │
          │  • Functional expert       │    │  physics-thrust experts:    │
          │  • Performance expert      │    │  spin · mass · 3D imaging · │
          │  reads the trace graph,    │    │  saturation · EW · detector │
          │  poses implementation Qs   │    │  answers physics + how-to   │
          └────────────────────────────┘    └─────────────────────────────┘
```

- **Yes — the sub-agents talk to each other.** The verifiable agent's three
  experts (**General / Functional / Performance** — your three groups) read a
  requirement off the traceability graph and ask the **theory agent** how it's
  really built. The theory agent answers from the White Paper. The orchestrator
  synthesizes a verdict and concrete next actions.
- **The theory agent is grounded on the White Paper** (`data/whitepaper/knowledge.json`),
  with one expert per physics thrust (nucleon spin, mass, 3D tomography, gluon
  saturation, electroweak/BSM, detector & radiation). Online, it also runs a
  **live literature/web search** to back its answers; offline it cites the White
  Paper's own reference list.

Watch one exchange in the **🤝 Agent dialogue** tab — that's the live demo.

---

## How we use LLMs / what is "agentic" here

| Where | LLM job | How it stays grounded (not hallucinating) |
|-------|---------|--------------------------------------------|
| **Node extraction** | classify each requirement's layer, pull the measurable criterion/units, judge *verifiable as written* | strict schema-constrained output; deterministic heuristic fallback |
| **Trace inference** | for a requirement with no stated parent, pick the single best parent | may only choose an **ID that exists**; every edge cites both IDs + a confidence + a one-line rationale |
| **Theory agent** | explain the physics, the instrumentation/materials, "are we following our manuals", and whether the data answers the question | answer is conditioned on the **retrieved White-Paper thrust + EPIC baseline facts**; cites a section |
| **Orchestrator** | route to the right expert; write the closing verdict | conditioned on graph facts (traceable? verified?) + the theory answer |
| **Gap-filling** | propose a V&V method + success criterion / a missing requirement | drafts are tied to a specific node or White-Paper capability for a human to accept |

**Agentic = a division of labour with a conversation.** One orchestrator delegates
to two sub-agents with different knowledge (the *database* vs. the *White Paper*),
they exchange questions and answers, and the orchestrator decides. Every step is
auditable, and the whole thing runs offline from the knowledge base so the demo
never depends on the network.

---

## Quick start

```bash
pip install -r requirements.txt

# 1. (re)build the bundled EIC dataset
python -m scripts.build_golden_data

# 2. organize the DB into the traceability graph (ingest → graph → analyze)
python -m src.pipeline

# 3. run the multi-agent review from the CLI (dialogue + coverage)
python -m src.agents

# 4. measure detection quality (precision / recall vs a baseline)
python -m src.evaluation

# 5. launch the interactive demo
streamlit run app.py

# 6. (optional) regenerate the presentation docs
python -m scripts.build_slide          # -> EIC_TraceGraph_OneSlide.pptx
python -m scripts.build_summary        # -> EIC_TraceGraph_Executive_Summary.pdf
```

Runs **with no setup and no API key** — the agents fall back to deterministic
reasoning over the White-Paper knowledge base. To enable Claude reasoning + web
literature search, copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`
(model defaults to `claude-opus-4-8`).

---

## The six views in the demo

1. **🤝 Agent dialogue** — pick a requirement; watch the orchestrator route it, the
   relevant expert challenge it, and the theory agent answer from the White Paper,
   ending in a verdict + fixes. *(the centerpiece)*
2. **🕸 Traceability graph** — mission goal → requirement → verification, gaps lit
   in red. **Hover any node** to see its parents, children, verifiers, the goals it
   traces to, and its physics thrust.
3. **📖 Theory vs reality** — per mission goal, the White-Paper capabilities we
   *want* vs. the requirements the DB actually *has*; shows the ~% coverage and the
   capabilities still missing, plus theory-drafted requirements to fill them.
4. **🚩 Gap report** — ranked structural findings (orphans, dangling, broken links,
   duplicates, unfilled templates, vague language, unsafe assumptions).
5. **🔎 Trace explorer** — a goal's flow-down and verification coverage.
6. **📊 Evaluation** — precision / recall vs. a string-matching baseline.

---

## Why it's defensible (for the judges)

1. **Grounding, not generation.** The verifiable side is pure graph algorithms
   (deterministic, explainable); the theory side is conditioned on retrieved
   White-Paper facts and cites them; every inferred trace link cites two real IDs +
   a confidence you can filter on.
2. **A measured result.** `src/evaluation.py` injects known defects into a clean
   set (which yields **zero** findings) and reports recall:

   > **TraceGraph recovers 7/7 injected defect categories (recall 1.00); a
   > string-matching baseline gets 2/7 (recall 0.29).**

3. **Organize, don't just grade.** Because the DB is a partial build-out, the
   *Theory vs reality* view maps how much of each physics goal is actually
   specified — and the theory agent drafts the missing requirements.

---

## Layout

| Area | File(s) |
|------|---------|
| Agent org (orchestrator, verifiable experts, theory agent, dialogue) | [src/agents.py](src/agents.py) |
| White-Paper knowledge base + retrieval | [data/whitepaper/knowledge.json](data/whitepaper/knowledge.json), [src/whitepaper.py](src/whitepaper.py) |
| Ingest / normalize the DB (flags typos, templates, duplicates) | [src/ingest.py](src/ingest.py), [src/schema.py](src/schema.py) |
| Node extraction · trace inference · graph engine · gap analytics | [src/extract_nodes.py](src/extract_nodes.py), [src/infer_edges.py](src/infer_edges.py), [src/graph_engine.py](src/graph_engine.py), [src/analytics.py](src/analytics.py) |
| Shared Claude client (structured · free-text · web search) | [src/llm.py](src/llm.py) |
| Frontend · evaluation · one-slide deck | [app.py](app.py), [src/evaluation.py](src/evaluation.py), [scripts/build_slide.py](scripts/build_slide.py) |

---

## Data note

The EIC portal is server-rendered HTML (no public API), so M1 includes a
best-effort scraper **and** a bundled **golden dataset** modeled closely on the
real database — same ID schemes (`G-GBL-*`, `F-*`, `P-ESR-MAG-TD:*`), WBS codes,
statuses, and the **real visible defects** (a duplicated `P-ESR-MAG-TD:273`, an
unfilled `… field Y (Yes or No)` template, a `crequirment` typo, `very low level`
/ `wherever possible` language, Master-Parameter-Table dependencies). The golden
set guarantees the demo runs; tick "Try live scrape" in the sidebar to merge in
live rows. The White-Paper knowledge base is distilled from *White Paper on the
Electron-Ion Collider in Preparation for the NSAC Long Range Plan* (EIC User
Group, Jan 2023).
