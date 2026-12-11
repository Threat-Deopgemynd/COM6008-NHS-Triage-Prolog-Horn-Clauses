"""
FILE: Logic/prolog_bridge.py
AUTHOR: 22326622
MODULE: COM6008 - Knowledge-based Systems in AI

This module defines the **PrologTriageBridge** class, a stateless bridge
between the Python hospital simulation and the SWI-Prolog inference engine
via ``pyswip``. Rather than scattering Prolog query strings and path handling
across the application, this class centralises all interaction with the
knowledge base behind a single Python interface.

When evaluating a patient's presentation, the bridge:

* Sanitises human-readable symptom strings into valid lowercase Prolog atoms.
* Passes the symptom list directly as an argument to the ``triage/4``
  predicate rather than mutating global Prolog memory via ``assertz/1`` and
  ``retractall/1``, preventing cross-patient state contamination across batch
  runs.
* Unpacks the resolved priority level, diagnosis, and fired rule identifier
  back into native Python types.

The :class:`PrologTriageBridge` class is injected into
:class:`Logic.patient_factory.patientfactory` by :mod:`main` and is also used
directly by :mod:`Tests.expert_system_test` to compare
``KnowledgeBase/triage_v1.pl`` and ``KnowledgeBase/triage_v2.pl``.
"""

import os
import re
from typing import List, Tuple
from pyswip import Prolog


class PrologTriageBridge:
    """
    A stateless wrapper around ``pyswip.Prolog`` for clinical triage queries.

    An instance of this class loads a single Prolog knowledge base file on
    construction and exposes :meth:`evaluate` so other modules can classify
    lists of symptom strings without needing to handle Prolog syntax, atom
    formatting, or platform-specific path rules.

    Because symptoms are passed as query arguments rather than stored in
    global Prolog memory, repeated calls to :meth:`evaluate` remain
    independent and reproducible.
    """

    def __init__(self, kb_path: str):
        """
        Initialise the SWI-Prolog engine and consult the specified knowledge base.

        The supplied path is resolved to an absolute path and verified before
        consulting; if the file does not exist, a ``FileNotFoundError`` is
        raised immediately. Backslashes are converted to forward slashes so
        SWI-Prolog can locate the file reliably on Windows.

        Parameters:
            kb_path: a relative or absolute path to the Prolog knowledge base
                file (for example, ``"KnowledgeBase/triage_v2.pl"``).
        """
        abs_path = os.path.abspath(kb_path)
        if not os.path.exists(abs_path):
            raise FileNotFoundError(f"Prolog Knowledge Base not found: {abs_path}")

        # SWI-Prolog requires forward slashes on Windows paths
        prolog_path = abs_path.replace("\\", "/")

        self.kb_path = abs_path
        self.prolog = Prolog()
        self.prolog.consult(prolog_path)

    @staticmethod
    def sanitize_symptom(symptom: str) -> str:
        """
        Convert a human-readable symptom string into a valid Prolog atom.

        Leading and trailing spaces are stripped, text is converted to
        lowercase, punctuation is removed, and internal whitespace is replaced
        with underscores (for example, ``"High Temperature"`` becomes
        ``"high_temperature"``).

        Parameters:
            symptom: a raw symptom string supplied by the generator or caller.

        Returns:
            A lowercase, underscore-separated string safe to use as a Prolog
            atom.
        """
        cleaned = re.sub(r"[^a-zA-Z0-9\s]", "", symptom.strip().lower())
        return re.sub(r"\s+", "_", cleaned)

    def evaluate(self, symptoms: List[str]) -> Tuple[int, str, str]:
        """
        Query the consulted Prolog knowledge base with a list of symptoms.

        Each non-empty symptom string is converted via :meth:`sanitize_symptom`,
        formatted as a Prolog list, and passed to ``triage/4``. The first
        resolved binding is unpacked into Python types. If the query produces
        no results, the method returns a safe Priority 5 fallback
        (``"undifferentiated_presentation"``, rule ``"R00"``).

        Parameters:
            symptoms: a list of human-readable symptom strings describing the
                patient's presenting indicators.

        Returns:
            A tuple ``(priority, diagnosis, rule_id)`` containing the integer
            urgency level (1 to 5), the inferred diagnosis string, and the
            identifier of the rule that fired.
        """
        # 1. Convert symptom strings into a Prolog atom list
        atoms = [self.sanitize_symptom(s) for s in symptoms if s and s.strip()]
        prolog_list = "[" + ", ".join(atoms) + "]"
        query = f"triage({prolog_list}, Priority, Diagnosis, RuleID)"

        # 2. Execute stateless query with defensive Priority 5 fallback
        results = list(self.prolog.query(query))
        if not results:
            return 5, "undifferentiated_presentation", "R00"

        # 3. Unpack first resolved binding into native Python types
        match = results[0]
        priority = int(match["Priority"])
        diagnosis = str(match["Diagnosis"])
        rule_id = str(match["RuleID"])
        return priority, diagnosis, rule_id


if __name__ == "__main__":
    # Smoke Test (Standalone V1 Baseline Check)
    print("--- Smoke Testing PrologTriageBridge (V1 KB) ---")
    bridge = PrologTriageBridge("KnowledgeBase/triage_v1.pl")

    test_cases = [
        ("Clear Sepsis (P1)", ["High Temperature", "Confusion", "Chills"]),
        ("Clear URI (P4)", ["Cough", "Sore Throat"]),
        ("Co-morbidity Flaw Check (URI + ACS -> Expect P1, V1 returns P4!)",
         ["Cough", "Sore Throat", "Chest Pain", "Shortness of Breath", "Sweating"]),
        ("Unknown Symptoms (Fallback P5)", ["Mild Itching"]),
    ]

    for label, syms in test_cases:
        p, diag, rule = bridge.evaluate(syms)
        print(f"{label}\n  -> Priority: {p} | Diagnosis: {diag} | Rule: {rule}\n")