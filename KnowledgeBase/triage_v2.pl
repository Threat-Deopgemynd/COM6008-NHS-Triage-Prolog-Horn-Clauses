% ==============================================================================
% FILE: KnowledgeBase/triage_v2.pl
% AUTHOR: 22326622
% MODULE: COM6008 - Knowledge-based Systems in AI
% DESCRIPTION: Version 2 (Refined) NHS Triage Expert System Knowledge Base.
%              25 rules organized into a 4-tier stratified architecture:
%                - Tier 1 (R01-R19): 19 Syndromic Diagnostic Rules
%                - Tier 2 (R20-R23):  4 Red-Flag Safety-Net Rules
%                - Tier 3 (R24):      1 Tier-Gated Co-morbidity Amplifier
%                - Tier 4 (R00):      1 Undifferentiated Fallback Rule
%
% REFINEMENTS FROM V1:
%   1. Replaced first-match cut (!) with exhaustive findall/3 + keysort/2
%      to enforce worst-case (highest urgency) priority resolution.
%   2. Stratified syndromic rules (clinical_diagnose/3) from single-symptom
%      red-flag overrides (red_flag/3) to prevent symptom double-counting.
%   3. Added Meta-Rule R24 to escalate urgency by one tier on genuine
%      multi-pathology co-morbidity while gating out trivial P4 noise.
% ==============================================================================

% --- ENTRY POINT (V2: Stratified Worst-Case Resolution) ---
% triage(+Symptoms, -BestPriority, -BestDiagnosis, -BestRuleID)
%   Exhaustively collects all matching candidates across Tiers 1-4 via findall/3
%   and orders them ascending by Priority with stable keysort/2, returning the
%   highest-urgency (lowest integer) outcome while preserving tier precedence on ties.
triage(Symptoms, BestPriority, BestDiagnosis, BestRuleID) :-
    findall(
        Priority-(Diagnosis-RuleID),
        candidate_triage(Symptoms, Priority, Diagnosis, RuleID),
        Matches
    ),
    keysort(Matches, [BestPriority-(BestDiagnosis-BestRuleID) | _]).

% candidate_triage(+Symptoms, -Priority, -Diagnosis, -RuleID)
%   Candidate precedence order (preserved by stable keysort/2 on equal priorities):
%   1. Specific syndromic diagnosis > 2. Co-morbid escalation > 3. Red flag > 4. Fallback
candidate_triage(Symptoms, Priority, Diagnosis, RuleID) :-
    clinical_diagnose(Symptoms, Diagnosis, RuleID),
    condition_priority(Diagnosis, Priority).

candidate_triage(Symptoms, Priority, Diagnosis, RuleID) :-
    comorbid_amplify(Symptoms, Priority, Diagnosis, RuleID).

candidate_triage(Symptoms, Priority, Diagnosis, RuleID) :-
    red_flag(Symptoms, Diagnosis, RuleID),
    condition_priority(Diagnosis, Priority).

candidate_triage(_, 5, undifferentiated_presentation, 'R00').

% --- TIER 3: META-RULE R24 (Tier-Gated Co-morbidity Severity Amplifier) ---
% comorbid_amplify(+Symptoms, -AmplifiedPriority, -AmplifiedDiagnosis, -RuleID)
%   Escalates urgency by one tier (BestDiagP - 1) strictly over Tier 1 matches.
%   Fires only when:
%     - Branch A: >= 2 distinct acute syndromic diagnoses (P <= 3) co-occur, OR
%     - Branch B: No acute diagnosis exists, and >= 2 distinct P4 diagnoses co-occur.
%   Never overwrites an existing Priority 1 diagnosis; ignores R20-R23 and R00.
comorbid_amplify(Symptoms, AmplifiedPriority, AmplifiedDiagnosis, 'R24') :-
    findall(
        P-D,
        (clinical_diagnose(Symptoms, D, _), condition_priority(D, P)),
        AllDiagMatches
    ),
    sort(AllDiagMatches, UniqueDiag),
    UniqueDiag = [BestDiagP-PrimaryDiag | _],
    BestDiagP > 1,
    (
        % Branch A: Compound acute multi-morbidity (two or more P2/P3 pathologies)
        findall(P-D, (member(P-D, UniqueDiag), P =< 3), AcuteMatches),
        length(AcuteMatches, AcuteCount),
        AcuteCount >= 2
    ;
        % Branch B: Compound minor presentations (two or more P4 pathologies)
        BestDiagP =:= 4,
        length(UniqueDiag, MinorCount),
        MinorCount >= 2
    ),
    AmplifiedPriority is BestDiagP - 1,
    atom_concat(comorbid_, PrimaryDiag, AmplifiedDiagnosis).

% --- TIER 1: SYNDROMIC DIAGNOSTIC RULES (R01 - R19) ---
% clinical_diagnose(+Symptoms, -Diagnosis, -RuleID)
%   Matches specific multi-symptom (or sentinel single-symptom) clinical syndromes.
%   Only predicates in this tier are visible to Meta-Rule R24.

% Minor & Routine Presentations (Priority 4)
clinical_diagnose(S, upper_respiratory_infection, 'R01') :-
    member(cough, S),
    member(sore_throat, S).

clinical_diagnose(S, viral_gastroenteritis, 'R02') :-
    member(persistent_nausea, S),
    member(persistent_diarrhea, S).

clinical_diagnose(S, tension_headache, 'R03') :-
    member(headache, S),
    member(fatigue, S).

clinical_diagnose(S, musculoskeletal_strain, 'R04') :-
    member(muscle_pain, S),
    member(back_pain, S).

clinical_diagnose(S, mild_allergic_reaction, 'R05') :-
    member(rash, S),
    member(swollen_skin, S).

clinical_diagnose(S, minor_laceration, 'R06') :-
    member(laceration, S).

% Urgent / Moderate Presentations (Priority 3)
clinical_diagnose(S, acute_asthma_exacerbation, 'R07') :-
    member(shortness_of_breath, S),
    member(wheezing, S).

clinical_diagnose(S, community_acquired_pneumonia, 'R08') :-
    member(high_temperature, S),
    member(cough, S),
    member(sputum_production, S).

clinical_diagnose(S, acute_appendicitis, 'R09') :-
    member(stomach_pain, S),
    member(persistent_vomiting, S),
    member(high_temperature, S).

clinical_diagnose(S, renal_colic, 'R10') :-
    member(back_pain, S),
    member(swollen_kidneys, S).

clinical_diagnose(S, septic_arthritis, 'R11') :-
    member(swollen_joints, S),
    member(high_temperature, S).

clinical_diagnose(S, severe_dehydration, 'R12') :-
    member(persistent_vomiting, S),
    member(persistent_diarrhea, S),
    member(dizziness, S).

% Very Urgent Presentations (Priority 2)
clinical_diagnose(S, suspected_stroke, 'R13') :-
    member(confusion, S),
    member(dizziness, S),
    member(headache, S).

clinical_diagnose(S, pulmonary_embolism, 'R14') :-
    member(chest_pain, S),
    member(shortness_of_breath, S),
    member(dizziness, S).

clinical_diagnose(S, diabetic_ketoacidosis, 'R15') :-
    member(persistent_vomiting, S),
    member(stomach_pain, S),
    member(confusion, S).

% Immediate / Life-Threatening Presentations (Priority 1)
clinical_diagnose(S, acute_coronary_syndrome, 'R16') :-
    member(chest_pain, S),
    member(shortness_of_breath, S),
    member(sweating, S).

clinical_diagnose(S, sepsis, 'R17') :-
    member(high_temperature, S),
    member(confusion, S),
    member(chills, S).

clinical_diagnose(S, bacterial_meningitis, 'R18') :-
    member(headache, S),
    member(stiff_neck, S),
    member(high_temperature, S).

clinical_diagnose(S, cardiac_arrest_or_collapse, 'R19') :-
    member(unconscious, S).

% --- TIER 2: RED-FLAG SAFETY-NET RULES (R20 - R23) ---
% red_flag(+Symptoms, -Diagnosis, -RuleID)
%   Captures isolated high-risk symptoms when full Tier 1 syndromic triads do not
%   unify. Deliberately decoupled from clinical_diagnose/3 so R24 cannot
%   double-count a shared symptom (e.g. high_temperature in appendicitis + R23).
red_flag(S, red_flag_chest_pain, 'R20') :-
    member(chest_pain, S).

red_flag(S, red_flag_respiratory_distress, 'R21') :-
    member(shortness_of_breath, S).

red_flag(S, red_flag_altered_mental_state, 'R22') :-
    member(confusion, S).

red_flag(S, red_flag_high_fever, 'R23') :-
    member(high_temperature, S).

% --- PRIORITY MAPPING (Manchester Triage System: 1=Immediate .. 5=Non-Urgent) ---
% condition_priority(+Diagnosis, -Priority)
%   Maps each Tier 1, Tier 2, and Tier 4 diagnosis atom to its MTS urgency tier.
condition_priority(cardiac_arrest_or_collapse, 1).
condition_priority(acute_coronary_syndrome, 1).
condition_priority(sepsis, 1).
condition_priority(bacterial_meningitis, 1).

condition_priority(suspected_stroke, 2).
condition_priority(pulmonary_embolism, 2).
condition_priority(diabetic_ketoacidosis, 2).
condition_priority(red_flag_chest_pain, 2).
condition_priority(red_flag_respiratory_distress, 2).
condition_priority(red_flag_altered_mental_state, 2).

condition_priority(acute_asthma_exacerbation, 3).
condition_priority(community_acquired_pneumonia, 3).
condition_priority(acute_appendicitis, 3).
condition_priority(renal_colic, 3).
condition_priority(septic_arthritis, 3).
condition_priority(severe_dehydration, 3).
condition_priority(red_flag_high_fever, 3).

condition_priority(upper_respiratory_infection, 4).
condition_priority(viral_gastroenteritis, 4).
condition_priority(tension_headache, 4).
condition_priority(musculoskeletal_strain, 4).
condition_priority(mild_allergic_reaction, 4).
condition_priority(minor_laceration, 4).

condition_priority(undifferentiated_presentation, 5).