% ==============================================================================
% FILE: KnowledgeBase/triage_v1.pl
% AUTHOR: 22326622
% MODULE: COM6008 - Knowledge-based Systems in AI
% DESCRIPTION: Version 1 (Baseline) NHS Triage Expert System Knowledge Base.
%              Contains 20 diagnostic/inference rules using Manchester Triage
%              System priorities (1 = Immediate, 5 = Non-urgent).
%
%              Evaluated via stateless queries from Logic/prolog_bridge.py and
%              benchmarked against triage_v2.pl in Tests/expert_system_test.py.
%
% NOTE (V1 LIMITATION): Uses naive top-down first-match selection (red cut !).
%       Lower-urgency rules placed above critical rules prune the proof tree on
%       the first match, causing under-triage when patients present with
%       overlapping symptoms (co-morbidities).
% ==============================================================================

% --- ENTRY POINT (V1: Naive First-Match Inference) ---
% triage(+Symptoms, -Priority, -Diagnosis, -RuleID)
%   Resolves a list of normalised symptom atoms to a single triage outcome by
%   matching the first satisfied diagnose/3 clause in top-down file order.
triage(Symptoms, Priority, Diagnosis, RuleID) :-
    diagnose(Symptoms, Diagnosis, RuleID),
    condition_priority(Diagnosis, Priority),
    !.  % Red cut: commits to first match and prunes higher-acuity rules below

% --- DIAGNOSTIC RULES (19 Rules + 1 Fallback = 20 Rules) ---
% diagnose(+Symptoms, -Diagnosis, -RuleID)
%   Matches a patient's symptom list against syndromic symptom combinations.

% Minor & Routine Presentations (Priority 4 — placed high in V1 to expose ordering flaws)
diagnose(S, upper_respiratory_infection, 'R01') :-
    member(cough, S),
    member(sore_throat, S).

diagnose(S, viral_gastroenteritis, 'R02') :-
    member(persistent_nausea, S),
    member(persistent_diarrhea, S).

diagnose(S, tension_headache, 'R03') :-
    member(headache, S),
    member(fatigue, S).

diagnose(S, musculoskeletal_strain, 'R04') :-
    member(muscle_pain, S),
    member(back_pain, S).

diagnose(S, mild_allergic_reaction, 'R05') :-
    member(rash, S),
    member(swollen_skin, S).

diagnose(S, minor_laceration, 'R06') :-
    member(laceration, S).

% Urgent / Moderate Presentations (Priority 3)
diagnose(S, acute_asthma_exacerbation, 'R07') :-
    member(shortness_of_breath, S),
    member(wheezing, S).

diagnose(S, community_acquired_pneumonia, 'R08') :-
    member(high_temperature, S),
    member(cough, S),
    member(sputum_production, S).

diagnose(S, acute_appendicitis, 'R09') :-
    member(stomach_pain, S),
    member(persistent_vomiting, S),
    member(high_temperature, S).

diagnose(S, renal_colic, 'R10') :-
    member(back_pain, S),
    member(swollen_kidneys, S).

diagnose(S, septic_arthritis, 'R11') :-
    member(swollen_joints, S),
    member(high_temperature, S).

diagnose(S, severe_dehydration, 'R12') :-
    member(persistent_vomiting, S),
    member(persistent_diarrhea, S),
    member(dizziness, S).

% Very Urgent Presentations (Priority 2)
diagnose(S, suspected_stroke, 'R13') :-
    member(confusion, S),
    member(dizziness, S),
    member(headache, S).

diagnose(S, pulmonary_embolism, 'R14') :-
    member(chest_pain, S),
    member(shortness_of_breath, S),
    member(dizziness, S).

diagnose(S, diabetic_ketoacidosis, 'R15') :-
    member(persistent_vomiting, S),
    member(stomach_pain, S),
    member(confusion, S).

% Immediate / Life-Threatening Presentations (Priority 1)
diagnose(S, acute_coronary_syndrome, 'R16') :-
    member(chest_pain, S),
    member(shortness_of_breath, S),
    member(sweating, S).

diagnose(S, sepsis, 'R17') :-
    member(high_temperature, S),
    member(confusion, S),
    member(chills, S).

diagnose(S, bacterial_meningitis, 'R18') :-
    member(headache, S),
    member(stiff_neck, S),
    member(high_temperature, S).

diagnose(S, cardiac_arrest_or_collapse, 'R19') :-
    member(unconscious, S).

% Fallback Rule (Priority 5 — fires only if no rule above unifies)
diagnose(_, undifferentiated_presentation, 'R00').

% --- PRIORITY MAPPING (Manchester Triage System: 1=Immediate .. 5=Non-Urgent) ---
% condition_priority(+Diagnosis, -Priority)
%   Maps each diagnostic atom to its integer Manchester Triage System urgency tier.
condition_priority(cardiac_arrest_or_collapse, 1).
condition_priority(acute_coronary_syndrome, 1).
condition_priority(sepsis, 1).
condition_priority(bacterial_meningitis, 1).

condition_priority(suspected_stroke, 2).
condition_priority(pulmonary_embolism, 2).
condition_priority(diabetic_ketoacidosis, 2).

condition_priority(acute_asthma_exacerbation, 3).
condition_priority(community_acquired_pneumonia, 3).
condition_priority(acute_appendicitis, 3).
condition_priority(renal_colic, 3).
condition_priority(septic_arthritis, 3).
condition_priority(severe_dehydration, 3).

condition_priority(upper_respiratory_infection, 4).
condition_priority(viral_gastroenteritis, 4).
condition_priority(tension_headache, 4).
condition_priority(musculoskeletal_strain, 4).
condition_priority(mild_allergic_reaction, 4).
condition_priority(minor_laceration, 4).

condition_priority(undifferentiated_presentation, 5).