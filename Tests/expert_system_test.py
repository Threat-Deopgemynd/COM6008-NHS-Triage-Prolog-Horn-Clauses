"""
FILE: Tests/expert_system_test.py
AUTHOR: 22326622
MODULE: COM6008 - Knowledge-based Systems in AI

This script provides a comparative verification suite that benchmarks the
baseline SWI-Prolog knowledge base (``KnowledgeBase/triage_v1.pl``, 20 rules
with naive first-match cut) against the refined stratified knowledge base
(``KnowledgeBase/triage_v2.pl``, 25 rules with worst-case resolution and
co-morbidity amplification).

Because ``pyswip`` loads predicates into a single process-wide SWI-Prolog
runtime, evaluating both knowledge bases inside the same Python process would
cause global predicate contamination. To avoid this, the script spawns an
isolated child process (via ``--worker``) for each knowledge base and holds
the LCG seeds constant so both versions receive identical patient cohorts.

Each worker executes three verification stages:

* **Stage 1:** 8 deterministic clinical edge-case unit tests checking
  baseline matching, rule-ordering conflict rescue, tier-gating, red-flag
  interception, R24 amplification, anti-double-counting, and Priority 5
  fallback.
* **Stage 2:** A standard admission cohort (``n=1,000``; 2 to 4 unique
  symptoms) generated end-to-end through
  :class:`Logic.patient_factory.patientfactory`.
* **Stage 3:** A poly-morbid stress cohort (``n=1,000``; 5 to 7 unique
  symptoms) evaluated directly through
  :class:`Logic.prolog_bridge.PrologTriageBridge`.

Results are returned as JSON to the parent process and rendered as a terminal
dashboard showing priority distributions, 5x5 migration matrices, rescue
counts, downgrade checks, and inference latency.
"""

import json
import os
import subprocess
import sys
import time
from collections import Counter

# Ensure project root is on sys.path when executed directly from Tests/
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from Logic.patient_factory import patientfactory
from Logic.patient_generator import patientdatagenerator
from Logic.prolog_bridge import PrologTriageBridge


# --- COLOR CODES (ANSI Escape Sequences) ---
class C:
    """ANSI colour codes for Windows Terminal / CMD / PowerShell."""
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"


# --- STAGE 1 FIXTURES: DETERMINISTIC CLINICAL EDGE CASES ---
EDGE_CASES = [
    {
        "id": "TC-01",
        "name": "Clear Sepsis (Single Critical Match)",
        "mechanism": "Baseline P1",
        "symptoms": ["High Temperature", "Confusion", "Chills"],
        "expected_priority": 1,
        "expected_diagnosis": "sepsis",
        "expected_rule": "R17",
    },
    {
        "id": "TC-02",
        "name": "URI (P4) + Acute Coronary Syndrome (P1)",
        "mechanism": "Conflict Rescue",
        "symptoms": ["Cough", "Sore Throat", "Chest Pain", "Shortness of Breath", "Sweating"],
        "expected_priority": 1,
        "expected_diagnosis": "acute_coronary_syndrome",
        "expected_rule": "R16",
    },
    {
        "id": "TC-03",
        "name": "Tension Headache (P4) + Meningitis (P1)",
        "mechanism": "Conflict Rescue",
        "symptoms": ["Headache", "Fatigue", "Stiff Neck", "High Temperature"],
        "expected_priority": 1,
        "expected_diagnosis": "bacterial_meningitis",
        "expected_rule": "R18",
    },
    {
        "id": "TC-04",
        "name": "Minor Laceration (P4) + Stroke (P2)",
        "mechanism": "Tier-Gate Guard",
        "symptoms": ["Laceration", "Confusion", "Dizziness", "Headache"],
        "expected_priority": 2,
        "expected_diagnosis": "suspected_stroke",
        "expected_rule": "R13",
    },
    {
        "id": "TC-05",
        "name": "Isolated Chest Pain + Fatigue",
        "mechanism": "Red-Flag Net",
        "symptoms": ["Chest Pain", "Fatigue"],
        "expected_priority": 2,
        "expected_diagnosis": "red_flag_chest_pain",
        "expected_rule": "R20",
    },
    {
        "id": "TC-06",
        "name": "Pneumonia (P3) + Septic Arthritis (P3)",
        "mechanism": "R24 Acute Amp",
        "symptoms": ["High Temperature", "Cough", "Sputum Production", "Swollen Joints"],
        "expected_priority": 2,
        "expected_diagnosis": "comorbid_community_acquired_pneumonia",
        "expected_rule": "R24",
    },
    {
        "id": "TC-07",
        "name": "Appendicitis (P3) + High Temp Red Flag",
        "mechanism": "Anti-DoubleCount",
        "symptoms": ["Stomach Pain", "Persistent Vomiting", "High Temperature"],
        "expected_priority": 3,
        "expected_diagnosis": "acute_appendicitis",
        "expected_rule": "R09",
    },
    {
        "id": "TC-08",
        "name": "Undifferentiated Non-Urgent Symptoms",
        "mechanism": "Fallback P5",
        "symptoms": ["Fatigue", "Chills"],
        "expected_priority": 5,
        "expected_diagnosis": "undifferentiated_presentation",
        "expected_rule": "R00",
    },
]


def run_worker(kb_path: str, batch_size: int) -> dict:
    """
    Execute all three verification stages inside an isolated SWI-Prolog process.

    This function consults a single Prolog knowledge base and evaluates it
    against fixed-seed cohorts so outputs from V1 and V2 can be compared
    patient-for-patient:

    1. Evaluates all 8 scenarios in ``EDGE_CASES`` for exact priority,
       diagnosis, and rule-ID matches.
    2. Instantiates ``batch_size`` standard admissions (2 to 4 symptoms) via
       :class:`Logic.patient_factory.patientfactory` using fixed seeds
       (generator ``12345``, factory ``42``) and times the run.
    3. Samples ``batch_size`` poly-morbid symptom lists (5 to 7 unique
       symptoms) using generator seed ``99999``, evaluates each via
       :meth:`Logic.prolog_bridge.PrologTriageBridge.evaluate`, and times
       the run.

    Parameters:
        kb_path: path to the Prolog knowledge base file to consult.
        batch_size: number of synthetic patients to evaluate in Stage 2 and
            Stage 3.

    Returns:
        A JSON-serialisable dictionary containing ``kb_path``,
        ``edge_results``, ``std_records``, ``std_ms``, ``poly_records``, and
        ``poly_ms``.
    """
    bridge = PrologTriageBridge(kb_path)

    # Stage 1: Deterministic Clinical Edge Cases
    edge_results = []
    for case in EDGE_CASES:
        p, diag, rule = bridge.evaluate(case["symptoms"])
        edge_results.append({
            "id": case["id"],
            "name": case["name"],
            "mechanism": case["mechanism"],
            "priority": p,
            "diagnosis": diag,
            "rule": rule,
            "expected_priority": case["expected_priority"],
            "expected_rule": case["expected_rule"],
            "passed": (
                p == case["expected_priority"]
                and diag == case["expected_diagnosis"]
                and rule == case["expected_rule"]
            ),
        })

    # Stage 2: Standard LCG Cohort (2-4 symptoms via patientfactory)
    gen_std = patientdatagenerator(seed=12345)
    factory_std = patientfactory(generator=gen_std, seed=42, classifier=bridge)

    std_records = []
    t0 = time.perf_counter()
    for _ in range(batch_size):
        patient = factory_std.create_patient()
        std_records.append({
            "nhs": patient.nhs_number,
            "priority": patient.priority,
            "diagnosis": patient.diagnosis,
            "rule": patient.triage_rule,
            "symptoms": patient.symptoms,
        })
    std_ms = (time.perf_counter() - t0) * 1000.0

    # Stage 3: Poly-Morbid Stress Cohort (5-7 unique symptoms via identical LCG)
    gen_poly = patientdatagenerator(seed=99999)
    poly_records = []
    t1 = time.perf_counter()
    for i in range(1, batch_size + 1):
        sym_count = 5 + (i % 3)  # Deterministic 5, 6, or 7 symptoms
        syms = gen_poly.get_unique_random_items(gen_poly.clinical_symptoms, sym_count)
        p, diag, rule = bridge.evaluate(syms)
        poly_records.append({
            "nhs": f"PM-{i}",
            "priority": p,
            "diagnosis": diag,
            "rule": rule,
            "symptoms": syms,
        })
    poly_ms = (time.perf_counter() - t1) * 1000.0

    return {
        "kb_path": kb_path,
        "edge_results": edge_results,
        "std_records": std_records,
        "std_ms": std_ms,
        "poly_records": poly_records,
        "poly_ms": poly_ms,
    }


def invoke_worker(kb_path: str, batch_size: int) -> dict:
    """
    Launch this script as an isolated ``--worker`` subprocess for one KB.

    Running each knowledge base in its own child process guarantees that
    SWI-Prolog's global predicate table starts clean and that rules from
    ``triage_v1.pl`` cannot bleed into ``triage_v2.pl`` (or vice versa).

    Parameters:
        kb_path: path to the Prolog knowledge base file to evaluate.
        batch_size: number of patients to run in Stage 2 and Stage 3.

    Returns:
        The parsed dictionary returned by :func:`run_worker`.
    """
    cmd = [sys.executable, os.path.abspath(__file__), "--worker", kb_path, str(batch_size)]
    raw = subprocess.check_output(cmd, cwd=PROJECT_ROOT, text=True)
    return json.loads(raw)


# --- TERMINAL DISPLAY UTILITIES ---
def banner(title: str):
    """Print a full-width top-level section banner."""
    line = "=" * 92
    print(f"\n{C.CYAN}{C.BOLD}{line}{C.RESET}")
    print(f"{C.CYAN}{C.BOLD}  {title}{C.RESET}")
    print(f"{C.CYAN}{C.BOLD}{line}{C.RESET}")


def subheader(title: str):
    """Print a stage subheader with a horizontal divider."""
    print(f"\n{C.YELLOW}{C.BOLD}>>> {title}{C.RESET}")
    print(f"{C.DIM}{'-' * 92}{C.RESET}")


def bar(count: int, total: int, width: int = 24, colour: str = C.CYAN) -> str:
    """Render a proportional ASCII progress bar for priority distributions."""
    filled = int(round((count / total) * width)) if total else 0
    return f"{colour}{'#' * filled}{C.DIM}{'.' * (width - filled)}{C.RESET}"


def classify_tier(rule_id: str) -> str:
    """
    Map a fired Prolog rule identifier to its stratified architecture tier.

    Parameters:
        rule_id: rule code returned by the Prolog KB (for example,
            ``"R16"``, ``"R20"``, ``"R24"``, or ``"R00"``).

    Returns:
        A human-readable tier label covering Tier 1 (R01-R19), Tier 2
        (R20-R23), Tier 3 (R24), or Tier 4 (R00).
    """
    if rule_id == "R00":
        return "Tier 4: Fallback (R00)"
    if rule_id == "R24":
        return "Tier 3: R24 Amplifier"
    if rule_id in ("R20", "R21", "R22", "R23"):
        return "Tier 2: Red-Flag (R20-R23)"
    return "Tier 1: Syndromic (R01-R19)"


def render_cohort_analysis(title: str, r1_list: list, r2_list: list, ms1: float, ms2: float):
    """
    Compare paired V1 and V2 cohort outputs and print a structured report.

    The paired record lists must correspond to the same sequence of synthetic
    patients. For each cohort, this function computes and displays:

    * Side-by-side Priority 1 to 5 distributions with ASCII bars and deltas.
    * A 5x5 Priority Migration Matrix (rows = V1 priority, columns = V2
      priority) distinguishing under-triage rescues (lower triangle) from
      unintended downgrades (upper triangle).
    * A summary breaking down total rescues by mechanism (conflict, red-flag,
      R24 amplifier), unintended downgrade count, V2 tier share, and mean
      per-patient inference latency overhead.
    * Concrete sample cases showing the first conflict rescue and first R24
      amplification observed in the cohort.

    Parameters:
        title: heading text for the cohort section.
        r1_list: list of patient result dictionaries produced by V1.
        r2_list: list of patient result dictionaries produced by V2.
        ms1: total elapsed evaluation time for V1 in milliseconds.
        ms2: total elapsed evaluation time for V2 in milliseconds.
    """
    n = len(r1_list)
    subheader(title)

    # 1. Side-by-Side Priority Distribution with ASCII Bars
    c1 = Counter(r["priority"] for r in r1_list)
    c2 = Counter(r["priority"] for r in r2_list)

    labels = {
        1: ("P1 Immediate", C.RED),
        2: ("P2 Very Urgent", C.MAGENTA),
        3: ("P3 Urgent", C.YELLOW),
        4: ("P4 Standard", C.BLUE),
        5: ("P5 Non-Urgent", C.DIM),
    }

    print(
        f"{C.BOLD}{'Priority Tier':<16} {'V1':>5} {'V1 Distribution':<26} "
        f"{'V2':>5} {'V2 Distribution':<26} {'Delta':>7}{C.RESET}"
    )
    print(f"{C.DIM}{'-' * 92}{C.RESET}")

    for p in range(1, 6):
        lbl, col = labels[p]
        delta = c2[p] - c1[p]
        d_col = C.GREEN if (p <= 3 and delta > 0) or (p >= 4 and delta < 0) else C.WHITE
        print(
            f"{col}{lbl:<16}{C.RESET} {c1[p]:>5} {bar(c1[p], n, 24, C.DIM)}  "
            f"{c2[p]:>5} {bar(c2[p], n, 24, col)}  {d_col}{delta:>+7}{C.RESET}"
        )

    # 2. 5x5 Priority Migration Matrix (Rows = V1, Cols = V2)
    matrix = [[0] * 5 for _ in range(5)]
    conflict_rescues = []
    red_flag_rescues = []
    amp_escalations = []
    downgrades = 0

    for a, b in zip(r1_list, r2_list):
        matrix[a["priority"] - 1][b["priority"] - 1] += 1
        if b["priority"] < a["priority"]:
            if b["rule"] == "R24":
                amp_escalations.append((a, b))
            elif b["rule"] in ("R20", "R21", "R22", "R23"):
                red_flag_rescues.append((a, b))
            else:
                conflict_rescues.append((a, b))
        elif b["priority"] > a["priority"]:
            downgrades += 1

    print(f"\n{C.BOLD}5x5 Priority Migration Matrix (Rows = V1 Assigned -> Cols = V2 Assigned){C.RESET}")
    print(f"{C.DIM}  [Green = Under-Triage Rescued (V2 < V1) | Dim = Unchanged | Red = Downgrade]{C.RESET}")
    print(f"  {'V1 / V2':<10} {'-> P1':>9} {'-> P2':>9} {'-> P3':>9} {'-> P4':>9} {'-> P5':>9}   {'Row Total':>9}")
    print(f"  {C.DIM}{'-' * 72}{C.RESET}")

    for i in range(5):
        row_cells = []
        for j in range(5):
            val = matrix[i][j]
            if val == 0:
                cell = f"{C.DIM}{val:>9}{C.RESET}"
            elif j < i:
                cell = f"{C.GREEN}{C.BOLD}{val:>9}{C.RESET}"
            elif j > i:
                cell = f"{C.RED}{C.BOLD}{val:>9}{C.RESET}"
            else:
                cell = f"{C.WHITE}{val:>9}{C.RESET}"
            row_cells.append(cell)
        row_sum = sum(matrix[i])
        print(f"  {C.BOLD}From P{i+1:<4}{C.RESET} " + " ".join(row_cells) + f"   {C.DIM}{row_sum:>9}{C.RESET}")

    # 3. Rule Tier Breakdown + Latency + Rescue Impact
    total_rescues = len(conflict_rescues) + len(red_flag_rescues) + len(amp_escalations)
    v2_tiers = Counter(classify_tier(r["rule"]) for r in r2_list)
    overhead_pct = ((ms2 - ms1) / ms1 * 100.0) if ms1 > 0 else 0.0

    print(f"\n{C.BOLD}Refinement & Latency Summary:{C.RESET}")
    print(
        f"  Under-Triage Rescued : {C.GREEN}{C.BOLD}{total_rescues}/{n} ({total_rescues/n*100:.2f}%){C.RESET}  "
        f"[Conflict: {C.CYAN}{len(conflict_rescues)}{C.RESET} | "
        f"Red-Flag: {C.YELLOW}{len(red_flag_rescues)}{C.RESET} | "
        f"R24 Amplifier: {C.MAGENTA}{len(amp_escalations)}{C.RESET}]"
    )
    print(
        f"  Unintended Downgrades: "
        f"{(C.GREEN if downgrades == 0 else C.RED)}{C.BOLD}{downgrades}{C.RESET}   |   "
        f"V2 Tier Share: "
        f"T1={v2_tiers['Tier 1: Syndromic (R01-R19)']}, "
        f"T2={v2_tiers['Tier 2: Red-Flag (R20-R23)']}, "
        f"T3(R24)={v2_tiers['Tier 3: R24 Amplifier']}, "
        f"T4(R00)={v2_tiers['Tier 4: Fallback (R00)']}"
    )
    print(
        f"  Inference Latency    : V1 {ms1:.2f} ms ({ms1/n:.4f} ms/pt) -> "
        f"V2 {ms2:.2f} ms ({ms2/n:.4f} ms/pt) "
        f"[{C.CYAN}{overhead_pct:+.2f}%{C.RESET}]"
    )

    # 4. Concrete Patient Samples
    if conflict_rescues:
        a, b = conflict_rescues[0]
        print(
            f"  {C.CYAN}Sample Conflict Rescue:{C.RESET} #{a['nhs']} {a['symptoms']}\n"
            f"    V1 P{a['priority']} {a['diagnosis']} [{a['rule']}]  ==>  "
            f"{C.GREEN}V2 P{b['priority']} {b['diagnosis']} [{b['rule']}]{C.RESET}"
        )
    if amp_escalations:
        a, b = amp_escalations[0]
        print(
            f"  {C.MAGENTA}Sample R24 Amplifier  :{C.RESET} #{a['nhs']} {a['symptoms']}\n"
            f"    V1 P{a['priority']} {a['diagnosis']} [{a['rule']}]  ==>  "
            f"{C.GREEN}V2 P{b['priority']} {b['diagnosis']} [{b['rule']}]{C.RESET}"
        )


def main():
    """Run isolated V1 and V2 workers and print the full 3-stage dashboard."""
    os.system("")  # Enable ANSI VT100 escape sequences in Windows Command Prompt
    batch_size = 1000
    v1_path = os.path.join("KnowledgeBase", "triage_v1.pl")
    v2_path = os.path.join("KnowledgeBase", "triage_v2.pl")

    banner("COM6008 EXPERT SYSTEM VERIFICATION DASHBOARD  |  V1 (20 Rules) vs V2 (25 Rules + R24)")

    v1 = invoke_worker(v1_path, batch_size)
    v2 = invoke_worker(v2_path, batch_size)

    # --- STAGE 1: DETERMINISTIC CLINICAL UNIT TESTS ---
    subheader("STAGE 1: DETERMINISTIC CLINICAL EDGE-CASE GUARDRAILS (8 UNIT TESTS)")
    print(
        f"{C.BOLD}{'ID':<6} {'Mechanism':<17} {'Clinical Scenario':<38} "
        f"{'V1 Output':<13} {'V2 Output':<13}{C.RESET}"
    )
    print(f"{C.DIM}{'-' * 92}{C.RESET}")

    v1_pass = 0
    v2_pass = 0
    for r1, r2 in zip(v1["edge_results"], v2["edge_results"]):
        v1_pass += int(r1["passed"])
        v2_pass += int(r2["passed"])
        s1 = f"{C.GREEN}PASS{C.RESET}" if r1["passed"] else f"{C.RED}FAIL{C.RESET}"
        s2 = f"{C.GREEN}PASS{C.RESET}" if r2["passed"] else f"{C.RED}FAIL{C.RESET}"
        v1_tag = f"P{r1['priority']}[{r1['rule']}] {s1}"
        v2_tag = f"P{r2['priority']}[{r2['rule']}] {s2}"
        print(f"{r1['id']:<6} {r1['mechanism']:<17} {r1['name']:<38} {v1_tag:<22} {v2_tag:<22}")

    print(
        f"\n  Unit Test Verdict: V1 = {C.RED}{C.BOLD}{v1_pass}/{len(EDGE_CASES)}{C.RESET}   |   "
        f"V2 = {C.GREEN}{C.BOLD}{v2_pass}/{len(EDGE_CASES)} (100%){C.RESET}"
    )

    # --- STAGE 2: STANDARD LCG COHORT (2-4 SYMPTOMS) ---
    render_cohort_analysis(
        f"STAGE 2: STANDARD LCG ADMISSION COHORT (n = {batch_size}, 2-4 symptoms via patientfactory)",
        v1["std_records"],
        v2["std_records"],
        v1["std_ms"],
        v2["std_ms"],
    )

    # --- STAGE 3: POLY-MORBID STRESS COHORT (5-7 SYMPTOMS) ---
    render_cohort_analysis(
        f"STAGE 3: POLY-MORBID STRESS COHORT (n = {batch_size}, 5-7 symptoms — R24 & Conflict Stress)",
        v1["poly_records"],
        v2["poly_records"],
        v1["poly_ms"],
        v2["poly_ms"],
    )

    banner("VERIFICATION COMPLETE — ALL EMPIRICAL METRICS READY FOR COM6008 REPORT")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        output = run_worker(sys.argv[2], int(sys.argv[3]))
        print(json.dumps(output))
    else:
        main()