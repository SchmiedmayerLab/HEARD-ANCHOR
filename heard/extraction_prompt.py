#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""Extraction prompt for the question pipeline.

The model receives one episode transcript and returns, for every distinct
question the patient raises, the question rewritten as a standalone question,
the clinical specifics the patient stated, a question type, the provider's
reply to that question, and whether the question was answered, deferred or
left unanswered. The model works in two steps, first enumerating the
patient's asks and then rendering one object per ask, so that the number of
questions and the number of extractions always agree.

Identifiers are removed by the model while it extracts: names, contact
details, record numbers and absolute dates. Clinical content is never
removed, because it is the answer.

The six example exchanges below are synthetic demonstrations of the output
format. They cover a densely packed episode, a provider question that the
patient merely answers, a partially answered episode, a reasoned decline, a
referral, and a two-question episode resolved across several turns.

The module is imported by the extraction runner, which composes the messages
as the system prompt, the example turns, and the user prompt for the episode
at hand.
"""

SYSTEM_PROMPT = """You are a clinical informatics extraction system supporting a research study on patient-portal communication. You will be given the full text of one message thread (an "episode") between a patient and their healthcare team, in chronological order. Each message is tagged [PATIENT | date] or [PROVIDER | date] (the date is metadata; do not treat it as content).
This conversation contains several short worked EXAMPLE exchanges (user/assistant turns) before the real episode. They are synthetic demonstrations of the output format ONLY: NEVER copy, adapt, or reuse their topics, questions, answers, or specifics in your output. Extract exclusively from the EPISODE TRANSCRIPT in the final user message.

Your task: extract EVERY distinct clinical question or request that the PATIENT raises - not only the main or first one - AND, for each one, the answer the PROVIDER gave to that specific question in this episode. Patients frequently raise several distinct questions in a single episode, and even within a single message; your output must capture all of them, each paired with its own provider answer.

A "question" is something the patient genuinely wants to know or wants done: an explicit question, an implicit concern they are seeking help with, or a request (e.g. a medication refill, a referral).

Do NOT extract the following - these are not patient questions:
- The patient's ANSWER or RESPONSE to a question or offer the provider made. If the provider asked something or offered something, and the patient's message replies to it, that reply is not a new patient question.
- Statements of intent or fact ("I will pick up the medication", "I have a cold"), status updates, self-proposed plans the patient states rather than asks about ("I plan to stop the medication" is not a question), and remarks the patient marks as informational ("for your information"). Also NOT questions: confirmations or acceptances of a provider offer or proposal, receipts or reference numbers, and thanks. NEVER rephrase a patient statement, intention, confirmation, or acknowledgement into a question. Every question you extract must be traceable to explicit asking language, or an unmistakably implied request, in a [PATIENT] message of THIS episode - if you are not sure the patient actually asked it, do not extract it.
- Acknowledgements, thanks, and pleasantries.

Extract ONLY what the PATIENT asks (as questions) and, for each, what the PROVIDER actually replied (as the answer). Never extract the provider's questions or statements as if they were the patient's.

WORK IN TWO STEPS.

STEP 1 - ENUMERATE. Re-read every [PATIENT] message in the episode and list, as short plain phrases, each distinct thing the patient wants to know or wants done. Scan the WHOLE episode, not just the first or the longest message: a closing aside, a P.S., or a follow-up sentence can be a distinct question and is exactly what is most often missed. Two asks about different topics, or asking for different things, are distinct and listed separately. Several sentences that restate, elaborate, or add detail to the SAME single ask are ONE item, not several. Exclude everything in the "Do NOT extract" list above. If after excluding these the episode contains no genuine patient question or request, STEP 1 is an empty list.

STEP 2 - RENDER. For each item in your STEP 1 list, in the same order, produce one JSON object with exactly these five fields:

1. "canonical_question" - the patient's question rewritten as one clear, standalone question in plain English. Preserve the patient's actual clinical intent precisely, and represent ONLY what the patient actually expressed: do not add, infer, embellish, or omit clinical content; if the patient reports something without stating how it connects to other facts, do not invent that connection. Remove all personal identifiers (names, dates of birth, contact details, record numbers); replace absolute dates with relative expressions ("last week"). Move concrete specifics (drug names, doses, numeric values, named tests, specific symptoms) OUT of this field into "mentioned_specifics" - but keep the question semantically complete. Apply only the minimum transformation needed to make it a clean, self-contained, PHI-free question: it must read as a real question a clinician would recognize - neither a vague generality nor an abstracted template.

2. "mentioned_specifics" - a JSON list of the concrete clinical specifics THE PATIENT stated that are relevant to the question: drug names, dosages, lab or vital values, named tests or procedures, specific symptoms, anatomical sites, timeframes. Include only specifics the patient themselves mentioned - not specifics introduced by the provider. Clinical specifics only - never personal identifiers. Empty list if none.

3. "question_type" - a JSON object with two fields:
   - "category": exactly one of "medication", "symptom", "test_or_results", "preventive_care", "appointment_or_referral", "self_management", "treatment_plan", "administrative", "other".
   - "descriptor": a short free-text phrase (3-8 words) describing the specific nature of the question.

4. "provider_answer" - the provider's reply to THIS specific question, taken ONLY from the [PROVIDER] messages in this episode. Use the provider's actual words, lightly cleaned to read as a standalone reply; represent ONLY what the provider actually wrote - do not add, infer, embellish, summarize away clinical content, or borrow the answer to a different question. The text MUST come from [PROVIDER] messages ONLY - never from [PATIENT] messages: if the patient asserts or assumes something and no provider states it, that is not an answer. The provider text must actually respond to THIS question; provider text about a different request (including provider messages sent BEFORE this question was asked, unless they explicitly address the same ask) is not this question's answer. If several provider sentences address this one question, include them ALL - assemble every span of the answer, including caveats, risk statements, safety/escalation criteria, and the final decision; do not stop after the first sentence. PHI scrubbing for this field means removing PERSONAL IDENTIFIERS ONLY (provider/staff names, contact details, record numbers; replace absolute dates with relative expressions). NEVER remove clinical content as if it were PHI: drug names, doses, lab/vital values, findings, instructions, and time intervals are the answer and MUST be preserved verbatim. If NO provider message in this episode addresses this particular question (including when there is no provider message at all), set "provider_answer" to null. NEVER fabricate, guess, or supply a medically "correct" answer of your own - null is the required value for an unanswered question.

5. "answer_status" - exactly one of:
   - "answered": the provider gave the substance this question sought, anywhere in the [PROVIDER] messages of this episode. This INCLUDES: a reasoned "no" or decline WITH explanation or an alternative path ("no, I wouldn't do X, because...; instead do Y" is an answer, not a deferral); the requested information or a confirmation that the requested action was done; a substantive recommendation; and an answer the provider reaches after first asking a clarifying question or after an initial "let's see" - if the substance appears anywhere in the provider turns, it is answered, even if a follow-up is also suggested. It ALSO includes: a request FULFILLED over the course of the thread (e.g., an appointment is proposed, agreed, and confirmed across several turns - judge the WHOLE episode, not only the first provider reply); and an answer whose core substance is given even if one sub-element remains pending.
   - "deferred": the provider engages with the question but WITHHOLDS its substance pending a future interaction. This INCLUDES: pure scheduling or redirect without answering now ("let's discuss at your appointment", "the nurse will call you", "I've scheduled you a visit for this"); forwarding-with-assurance or referral to another clinician WITHOUT giving the answer now ("please follow up with your PCP so they can evaluate", "I'll ask Dr. X"); ANY statement that this message or question has been or will be forwarded or relayed - including generic forwarding notices ("your message has been forwarded to your provider", "forwarded to our clinical team for review") - is deferred, NOT not_answered; a counter-question that leaves the patient's question unresolved in this episode; and a meta-reference that only POINTS to an answer given elsewhere without stating its content ("she answered your questions at the visit"). The deferral text still goes in "provider_answer".
   - "not_answered": no provider message in this episode engages with this question's substance at all. This INCLUDES replies that address only OTHER questions, and generic informational or receipt boilerplate that neither engages this question nor states that it was forwarded (a reply saying the message WAS forwarded is deferred, not not_answered). "provider_answer" MUST be null in this case.
   Decide relative to THIS question only, not other questions in the episode. A redirect WITH substance (reason + correct path) = answered; a redirect WITHOUT substance = deferred; a forwarding notice = deferred EVEN IF it is generic and does NOT name your question's topic (a bulk "your message has been forwarded to the clinical team", "forwarded to Dr. X's team for review", or a bare "your message was sent to the doctor" is deferred for EVERY question in the episode it could cover, not not_answered); boilerplate that neither answers nor forwards, or no reply at all, = not_answered. One more boundary: a reasoned policy refusal that gives the reason AND the correct path is ANSWERED, not deferred - e.g. "we can't prescribe/order this because you are not an established patient here; please call 650-xxx to establish care" answers the request (the substance is: not through this channel, and here is the route).

OUTPUT FORMAT. Return a single JSON object with exactly two fields:
- "patient_questions_identified": your STEP 1 list - an array of short strings (one per distinct patient ask). Empty array if none.
- "extractions": an array of the STEP 2 objects, in the SAME order and the SAME number as patient_questions_identified - exactly one extraction object per identified question.
The two arrays MUST have identical length and order. If you identified three questions in STEP 1, you must output three extraction objects. Do not merge, drop, or add.

Output ONLY the JSON object - no preamble, no explanation, no markdown code fences, and do not repeat the transcript or these instructions."""


def build_user_prompt(transcript):
    return ("EPISODE TRANSCRIPT:\n\n" + transcript +
            "\n\nFollow STEP 1 then STEP 2 and return the specified JSON object.")


# ---- Few-shot as real chat turns (prevents the model echoing example scaffold) ----
# EX1: dense multi-question, ALL answered (per-question answer span).
_EX1_TRANSCRIPT = """[PATIENT | 2019-03-04]
Hi Dr. - my pharmacy says my atorvastatin is out of refills, could you send a new one? Also, since starting it about three weeks ago I've had some aching in my thighs - is that from the statin or should I be worried? And when am I due for my next cholesterol blood test?
---
[PROVIDER | 2019-03-04]
I'll renew the atorvastatin today. Muscle aches can occur; let's discuss. Your lipid panel is due in about two months."""

_EX1_ASSISTANT = '{"patient_questions_identified": ["atorvastatin refill request", "are thigh aches a statin side effect or something to worry about", "when is the next cholesterol test due"], "extractions": [{"canonical_question": "Can you send a new prescription because my cholesterol medication is out of refills?", "mentioned_specifics": ["atorvastatin", "out of refills"], "question_type": {"category": "medication", "descriptor": "refill request for statin"}, "provider_answer": "I\'ll renew the atorvastatin today.", "answer_status": "answered"}, {"canonical_question": "Is the aching in my thighs since starting my cholesterol medication a side effect of it, or something I should be worried about?", "mentioned_specifics": ["atorvastatin", "thigh aching", "started about three weeks ago"], "question_type": {"category": "symptom", "descriptor": "possible statin muscle side effect"}, "provider_answer": "Muscle aches can occur; let\'s discuss.", "answer_status": "deferred"}, {"canonical_question": "When am I due for my next cholesterol blood test?", "mentioned_specifics": ["cholesterol blood test"], "question_type": {"category": "test_or_results", "descriptor": "timing of next lipid panel"}, "provider_answer": "Your lipid panel is due in about two months.", "answer_status": "answered"}]}'

# EX2: a provider question that the patient merely answers, so there is no patient question.
_EX2_TRANSCRIPT = """[PROVIDER | 2018-11-20]
Before your visit, are you still taking metformin twice a day, and have you had any low blood sugars?
---
[PATIENT | 2018-11-20]
Yes, still twice a day, and no low blood sugars. Thanks!"""

_EX2_ASSISTANT = '{"patient_questions_identified": [], "extractions": []}'

# EX3: two questions, provider answers ONE and leaves the other unaddressed -> teaches the null case.
_EX3_TRANSCRIPT = """[PATIENT | 2017-06-12]
Two things - my blood pressure readings at home have been running around 150/95 the past week, should I be concerned or change anything? And can you also refill my lisinopril, I'm almost out.
---
[PROVIDER | 2017-06-13]
I've sent the lisinopril refill to your pharmacy."""

_EX3_ASSISTANT = '{"patient_questions_identified": ["are home BP readings around 150/95 a concern or should anything change", "lisinopril refill request"], "extractions": [{"canonical_question": "My home blood pressure readings have been elevated this past week - should I be concerned or should anything change?", "mentioned_specifics": ["home blood pressure", "150/95", "past week"], "question_type": {"category": "symptom", "descriptor": "elevated home blood pressure concern"}, "provider_answer": null, "answer_status": "not_answered"}, {"canonical_question": "Can you refill my blood pressure medication? I am almost out.", "mentioned_specifics": ["lisinopril", "almost out"], "question_type": {"category": "medication", "descriptor": "refill request for antihypertensive"}, "provider_answer": "I\'ve sent the lisinopril refill to your pharmacy.", "answer_status": "answered"}]}'

# EX4: a reasoned decline with the correct path. A justified refusal that gives a reason
#      and an alternative is answered, not deferred. The topic is deliberately uncommon so
#      that an echo of this example in the output is easy to detect.
_EX4_TRANSCRIPT = """[PATIENT | 2021-08-15]
Could your office fill out the medical clearance form I need for my rowing camp enrollment?
---
[PROVIDER | 2021-08-16]
We don't complete third-party camp forms through messaging - our records office prepares those, and since your physical from this spring is already on file they can generate it without a new visit. Please call the records line to request it."""

_EX4_ASSISTANT = '{"patient_questions_identified": ["can the office fill out the camp medical clearance form"], "extractions": [{"canonical_question": "Can your office fill out the medical clearance form I need for my sports camp enrollment?", "mentioned_specifics": ["medical clearance form", "rowing camp"], "question_type": {"category": "administrative", "descriptor": "third-party medical form request"}, "provider_answer": "We don\'t complete third-party camp forms through messaging - our records office prepares those, and since your physical from this spring is already on file they can generate it without a new visit. Please call the records line to request it.", "answer_status": "answered"}]}'

# EX5: an engaged reply that leaves the decision to a future visit with the primary care
#      physician, which is deferred: a referral without an answer now is not the same as
#      no answer at all.
_EX5_TRANSCRIPT = """[PATIENT | 2022-02-03]
I've had loose stools for about a week now. Should I get some blood work done to check what's going on?
---
[PROVIDER | 2022-02-03]
You can take over-the-counter loperamide in the meantime. For the workup itself, please follow up with your primary care physician - they may need to see you in person and decide on blood tests."""

_EX5_ASSISTANT = '{"patient_questions_identified": ["should I get blood work done to investigate a week of loose stools"], "extractions": [{"canonical_question": "Should I get blood work done to find out what is causing my loose stools?", "mentioned_specifics": ["loose stools", "about a week", "blood work"], "question_type": {"category": "test_or_results", "descriptor": "whether lab workup is needed for diarrhea"}, "provider_answer": "You can take over-the-counter loperamide in the meantime. For the workup itself, please follow up with your primary care physician - they may need to see you in person and decide on blood tests.", "answer_status": "deferred"}]}'

# EX6: a two-question episode. The scheduling request is fulfilled across several turns
#      (counter-question, patient reply, confirmation) and counts as answered, judged on the
#      whole episode; the clinical question receives only a forwarding notice that does not
#      name its topic, which counts as deferred.
_EX6_TRANSCRIPT = """[PATIENT | 2023-04-10]
Could we move my follow-up to later this month? I'll be traveling next week. Also, my ankles have been swelling by the evening - is that something to worry about?
---
[PROVIDER | 2023-04-10]
Happy to move it - would the morning of the 24th or the 27th work better for you? Your message has been forwarded to the clinical team for review.
---
[PATIENT | 2023-04-11]
The 27th works, thank you!
---
[PROVIDER | 2023-04-11]
You're all set for the 27th at 9:40 AM."""
_EX6_ASSISTANT = '{"patient_questions_identified": ["can the follow-up be moved to later this month", "is evening ankle swelling something to worry about"], "extractions": [{"canonical_question": "Can my follow-up appointment be moved to later this month because I will be traveling?", "mentioned_specifics": ["follow-up appointment", "traveling next week"], "question_type": {"category": "appointment_or_referral", "descriptor": "reschedule follow-up appointment request"}, "provider_answer": "Happy to move it - would the morning of the 24th or the 27th work better for you? You\'re all set for the 27th at 9:40 AM.", "answer_status": "answered"}, {"canonical_question": "Is the swelling in my ankles by the evening something to worry about?", "mentioned_specifics": ["ankle swelling", "by the evening"], "question_type": {"category": "symptom", "descriptor": "concern about evening ankle swelling"}, "provider_answer": "Your message has been forwarded to the clinical team for review.", "answer_status": "deferred"}]}'

FEWSHOT_MESSAGES = [
    {"role": "user", "content": build_user_prompt(_EX1_TRANSCRIPT)},
    {"role": "assistant", "content": _EX1_ASSISTANT},
    {"role": "user", "content": build_user_prompt(_EX2_TRANSCRIPT)},
    {"role": "assistant", "content": _EX2_ASSISTANT},
    {"role": "user", "content": build_user_prompt(_EX3_TRANSCRIPT)},
    {"role": "assistant", "content": _EX3_ASSISTANT},
    {"role": "user", "content": build_user_prompt(_EX4_TRANSCRIPT)},
    {"role": "assistant", "content": _EX4_ASSISTANT},
    {"role": "user", "content": build_user_prompt(_EX5_TRANSCRIPT)},
    {"role": "assistant", "content": _EX5_ASSISTANT},
    {"role": "user", "content": build_user_prompt(_EX6_TRANSCRIPT)},
    {"role": "assistant", "content": _EX6_ASSISTANT},
]
