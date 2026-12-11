# NHS Triage Expert System (Hybrid Python–SWI-Prolog)

Author: 22326622
Module: COM6008 Knowledge-Based Systems in AI
Legacy Host Infrastructure: COM5013 Algorithms & Data Structures
------------------------------------------------------------

## Project Overview

This submission extends a pre-existing NHS Accident & Emergency discrete-event
triage simulator (engineered in COM5013) into a deterministic, auditable
Clinical Decision Support System (CDSS). Stochastic integer-priority allocation
is replaced by a 4-tier stratified SWI-Prolog Horn-clause knowledge base
(`KnowledgeBase/triage_v2.pl`) queried through a stateless Python bridge
(`Logic/prolog_bridge.py`), with an isolated A/B verification harness
(`Tests/expert_system_test.py`) benchmarking the baseline 20-rule engine
against the refined 25-rule engine.

### Architectural Provenance

* **Unmodified COM5013 Host (`Structures/`, `Logic/sorting_algorithms.py`):**
  Custom `LinkedQueue`, `LinkedStack`, `CircularQueue`, separate-chaining
  `HashMap`, `node`, and stable `merge_sort` retained unchanged as the host
  execution environment.
* **Targeted COM6008 Integration Hooks (`main.py`, `patient_generator.py`,
  `patient_factory.py`, `patient_record.py`):** Added 26 standardised clinical
  symptoms, without-replacement LCG sampling, optional symbolic classifier
  injection (`classifier=None` preserves legacy LCG benchmarks), read-only
  provenance properties (`symptoms`, `diagnosis`, `triage_rule`), and
  explainable CLI display in Options `[1]` and `[2]`.
* **Net-New COM6008 Modules (`KnowledgeBase/`, `Logic/prolog_bridge.py`,
  `Tests/expert_system_test.py`):** 20-rule V1 baseline KB, 25-rule 4-tier
  stratified V2 KB, stateless `pyswip` bridge, and subprocess-isolated
  3-stage empirical verification suite.

------------------------------------------------------------

## Technical Architecture

### Symbolic Knowledge Bases (`KnowledgeBase/`)

* **`triage_v1.pl` (Baseline — 20 Rules):** 19 syndromic diagnostic rules
  (`R01–R19`) plus a Priority 5 fallback (`R00`). Uses naive top-down
  first-match inference with a red cut (`!`), intentionally exposing
  rule-ordering under-triage bias on poly-morbid patients.
* **`triage_v2.pl` (Refined — 25 Rules, 4 Tiers):** Replaces the red cut with
  exhaustive `findall/3` aggregation and stable ascending `keysort/2` to
  guarantee worst-case (highest urgency) priority resolution across four tiers:
  * **Tier 1 (`R01–R19`):** 19 syndromic diagnostic rules (`clinical_diagnose/3`,
    Priorities 1–4).
  * **Tier 2 (`R20–R23`):** 4 isolated red-flag safety nets (`red_flag/3`,
    Priorities 2–3).
  * **Tier 3 (`R24`):** Tier-gated co-morbidity severity amplifier
    (`comorbid_amplify/4`), escalating urgency by one tier strictly over Tier 1
    multi-pathology matches while preventing red-flag double-counting and
    Priority 4 noise inflation.
  * **Tier 4 (`R00`):** Undifferentiated Priority 5 fallback.

### Bridge & Verification (`Logic/`, `Tests/`)

* **`Logic/prolog_bridge.py` (`PrologTriageBridge`):** Normalises Windows
  file paths, sanitises human-readable symptom strings into lowercase
  underscored Prolog atoms, and executes stateless `triage/4` queries without
  mutating global Prolog memory (`assertz/1`/`retractall/1`).
* **`Tests/expert_system_test.py`:** Spawns isolated `--worker` subprocesses
  for `triage_v1.pl` and `triage_v2.pl` to eliminate cross-KB predicate
  contamination while holding LCG seeds constant across:
  1. **Stage 1:** 8 deterministic clinical edge-case unit guardrails (`TC-01`
     to `TC-08`).
  2. **Stage 2:** Standard LCG admission cohort (`n=1,000`; 2–4 unique symptoms
     via `patientfactory`).
  3. **Stage 3:** Poly-morbid stress cohort (`n=1,000`; 5–7 unique symptoms via
     `PrologTriageBridge`).

### Legacy Host Infrastructure (`Structures/`, `Logic/`)

* **`Structures/`:** `node.py`, `linked_structures.py` (`LinkedQueue`,
  `LinkedStack`), `array_structures.py` (`CircularQueue`), and `hashmap.py`
  (separate-chaining `HashMap` with dynamic resizing).
* **`Logic/`:** `sorting_algorithms.py` (stable `merge_sort`), plus the
  hook-extended `patient_generator.py`, `patient_factory.py`, and
  `patient_record.py`.
* **`main.py`:** Interactive Hospital Administration System (HAS) CLI booting
  with `KnowledgeBase/triage_v2.pl` injected into `patientfactory`.

------------------------------------------------------------

## File Structure

```text
/COM6008-NHS-Triage-Prolog-Horn-Clauses
|
├── main.py                        # HAS CLI entry point (V2 Prolog triage + legacy diagnostics)
├── README.md                      # This document
|
├── KnowledgeBase/                 # [COM6008] SWI-Prolog knowledge bases
│   ├── triage_v1.pl               # Baseline 20-rule KB (naive first-match cut)
│   └── triage_v2.pl               # Refined 25-rule 4-tier stratified KB + R24
|
├── Logic/                         # Core logic and symbolic bridge
│   ├── __init__.py
│   ├── prolog_bridge.py           # [COM6008] Stateless Python-to-SWI-Prolog bridge (pyswip)
│   ├── patient_generator.py       # LCG generator + [COM6008] 26 symptoms & unique sampling
│   ├── patient_factory.py         # Patient factory + [COM6008] classifier injection
│   ├── patient_record.py          # Patient container + [COM6008] provenance properties
│   └── sorting_algorithms.py      # [COM5013] Stable merge sort (unmodified)
|
├── Structures/                    # [COM5013] Custom data structures (unmodified)
│   ├── __init__.py
│   ├── node.py                    # Linked node primitive
│   ├── linked_structures.py       # LinkedQueue (FIFO) and LinkedStack (LIFO)
│   ├── array_structures.py        # CircularQueue fixed-size ring buffer
│   └── hashmap.py                 # HashMap with separate chaining
|
└── Tests/                         # [COM6008] Empirical verification suite
    └── expert_system_test.py      # Subprocess-isolated V1 vs V2 verification dashboard
```

------------------------------------------------------------

## Usage Instructions

### Prerequisites

* **Python 3.10+**
* **SWI-Prolog** installed and available on the system `PATH` (64-bit SWI-Prolog matching Python architecture).
* **`pyswip`** Python bindings:

```bash
pip install pyswip
```

### 1. Running the COM6008 Verification Suite (V1 vs V2)

From the project root directory, execute:

```bash
python Tests/expert_system_test.py
```

This runs both knowledge bases in isolated subprocesses and prints Stage 1
unit-test verdicts, Stage 2 and Stage 3 priority distributions, 5x5 Priority
Migration Matrices, rescue/downgrade summaries, inference latency overhead,
and concrete conflict/R24 rescue examples.

### 2. Running the Live Triage CLI

From the project root directory, execute:

```bash
python main.py
```

When prompted for credentials, enter:

* **Username:** `SystemAdmin`
* **Password:** `22326622`

### CLI Menu Options

1. **Patient Search (NHS Number) & Hand-off** – Retrieves a patient via
   `HashMap`, displays their priority, blood type, inferred Prolog
   `diagnosis`, fired `triage_rule` ID, and presenting `symptoms`, and allows
   queue hand-off (Pharmacy `LinkedQueue`, Blood Lab `CircularQueue`) or
   `LinkedStack` history inspection.
2. **View Recent Admissions (Sorted by Priority)** – Displays the top five
   highest-acuity patients from the merge-sorted master list along with each
   patient's inferred diagnosis and fired rule ID.
3. **System Statistics & Queue Status (Micro)** – Displays database capacity,
   record count, queue occupancy, and latest admin action, with optional queue
   processing.
4. **Run System Diagnostics (Stress Test)** – Executes legacy COM5013
   data-structure benchmarks (`merge_sort` up to `N=32,000`, `LinkedQueue` vs
   `list.pop(0)`, `CircularQueue` bounds, `HashMap` collision retention) using
   `classifier=None` to isolate sorting complexity from Prolog bridge latency.
5. **View & Clear Admin Action Log (Stack Unwind)** – Unwinds the admin LIFO
   stack with optional permanent clear or reverse-order restore.
6. **Discharge and Refill (Macro)** – Discharges up to three pharmacy patients,
   clears the lab buffer, admits five new Prolog-classified patients, and
   re-sorts the master list.
7. **Logout** – Exits the application.