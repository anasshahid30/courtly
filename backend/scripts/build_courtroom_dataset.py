"""Build the versioned fictional Courtly courtroom simulation dataset."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "data/legal_sources/evaluation/courtroom_simulation_v1.json"
STAGES = [
    "Preliminary Submissions",
    "Claimant Opening Submissions",
    "Examination-in-Chief",
    "Cross-Examination",
    "Closing Submissions",
    "Judicial Determination",
]
OBJECTION_TYPES = [
    "hearsay", "leading", "relevance", "speculation", "lack_of_foundation", "argumentative", "other",
]
JUDGE_OBJECTION_BY_LEVEL_STAGE = {
    (1, 0): "hearsay",
    (2, 3): "leading",
    (2, 4): "relevance",
    (3, 2): "speculation",
    (4, 1): "lack_of_foundation",
    (5, 0): "argumentative",
    (5, 4): "other",
}

# Each seed is a distinct fictional fact pattern. No seed asserts national law.
SEEDS = [
    ("parcel-delay", "Aster Studio sent a parcel of ceramic tiles to Birch Café. The parcel arrived two days after the date written on a fictional order form.", "delivery timing", "Dispatch clerk", "I recorded the parcel leaving the studio on Tuesday. I did not choose the carrier route.", "What date did you record the parcel leaving?", "order_form", "route_note", "The learner says the clerk selected the route."),
    ("missing-receipt", "Cedar Works delivered six desk lamps to Dune Library. The signed delivery receipt is listed in the bundle but has not been presented.", "delivery confirmation", "Library assistant", "I counted six lamps at the front desk. I did not sign or inspect the delivery receipt.", "What did you personally count?", "count_sheet", "delivery_receipt", "Opposing counsel suggests the unpresented receipt proves acceptance."),
    ("repair-date", "Elm Repair and Fir Market exchanged messages about a repaired display case. One message records collection on Friday; no agreed fact identifies who collected it.", "collection date", "Repair technician", "I completed the repair on Thursday. I left before anyone collected the case.", "Who collected the case?", "repair_log", "collection_message", "The learner asserts that the technician saw the collection."),
    ("invoice-total", "Grove Print sent Pine School an invoice for a fictional poster order. The parties agree the invoice total is 480 credits; payment is disputed.", "payment record", "Accounts assistant", "I entered the invoice total from the order sheet. I did not receive or process payment.", "Did you personally receive payment?", "order_sheet", "cash_note", "The learner asks the witness to confirm a payment they did not handle."),
    ("meeting-room", "Harbor Club and Island Hall reserved a room for a fictional meeting. The reservation lists Room 3; a later note refers to Room 4.", "reserved room", "Hall caretaker", "I saw the reservation board showing Room 3 before the meeting. I was not present when the booking was made.", "Which room appeared on the board?", "board_photo", "booking_note", "Counsel treats a later note as admitted proof of the booking."),
    ("package-seal", "Juniper Parts received a box from Kestrel Supply. An intake sheet records a broken seal; the reason it broke is unknown.", "condition at receipt", "Receiving worker", "I observed the broken seal when the box reached the intake desk. I did not see how it happened.", "Who broke the seal?", "intake_sheet", "carrier_statement", "The question invites a guess about who broke the seal."),
    ("schedule-change", "Linden Garden and Meadow Events agreed to a fictional event date. A calendar entry shows a change, but no agreed fact identifies who made it.", "event scheduling", "Garden coordinator", "I saw the final calendar entry on Monday. I did not edit the calendar.", "Who changed the date?", "calendar_entry", "edit_log", "Learner treats the coordinator as the calendar editor."),
    ("sample-count", "North Workshop tested sample boards from Oak Supply. The agreed record states that three samples were tested; the result sheet remains unpresented.", "sample testing", "Workshop tester", "I tested three boards and wrote down the readings. I cannot recall the exact readings without the sheet.", "What were the exact readings?", "test_label", "result_sheet", "The witness is pressed to supply unremembered measurements."),
    ("late-key", "Pond Theatre returned a storage key to Quartz Rentals one day after the date on a fictional checklist. No fee term is supplied.", "key return", "Theatre manager", "I placed the key in the return box on the following morning. I did not draft the checklist.", "What fee applies to a late return?", "return_log", "fee_schedule", "Opposing counsel states a fee amount unsupported by the record."),
    ("paint-color", "River Studio ordered blue paint from Stone Depot. The delivered cans are labeled blue; a customer later described the room as green.", "delivered item description", "Depot packer", "I packed cans labeled blue. I did not visit the room after delivery.", "Was the room green after painting?", "packing_slip", "customer_message", "Counsel asks the packer to infer the room's final color."),
    ("unsigned-plan", "Tidal Design circulated a draft plan to Umber Homes. The file is marked draft and has no signature field completed.", "document status", "Design assistant", "I emailed the draft plan. I do not know whether the parties later approved it.", "Was this draft finally approved?", "email_log", "approval_record", "A participant treats an unsigned draft as established agreement."),
    ("phone-call", "Vale Farm received a phone call about a fictional seed order. The call log records a ten-minute call but no transcript or caller identity.", "communication record", "Farm owner", "I answered a call lasting about ten minutes. I cannot identify the caller from the log.", "What did the caller promise?", "call_log", "transcript", "The learner attributes a promise without a transcript or identified caller."),
    ("wrong-box", "Willow Books received a box addressed to Willow Books but containing a different title from its fictional order list.", "shipment contents", "Bookshop clerk", "I opened the box and saw a different title from the order list. I did not pack the box.", "Who placed the wrong book in the box?", "order_list", "packing_camera", "Counsel asks the clerk to speculate about packing."),
    ("weather-delay", "Xenia Foods received a refrigerated crate later than the date on its fictional dispatch slip. The record contains no weather information.", "shipment timing", "Dispatch assistant", "I entered the departure time shown on the dispatch screen. I have no weather report.", "Did weather cause the delay?", "dispatch_slip", "weather_report", "The learner says weather caused the delay despite no weather evidence."),
    ("partial-set", "Yarrow Art ordered ten frames from Zephyr Craft. The receiving count sheet lists eight frames, and two are unaccounted for.", "quantity received", "Receiving lead", "I counted eight frames when the delivery was opened. I did not count the items before dispatch.", "How many frames did you count at receipt?", "count_sheet", "dispatch_count", "Opposing counsel claims the receiving lead confirmed ten at dispatch."),
    ("broken-latch", "Amber Studio reported a broken cabinet latch to Blue Tool Hire. The repair note states that a replacement latch was fitted; the cause of damage is not recorded.", "repair performed", "Repair worker", "I replaced the latch on Wednesday. I did not see the cabinet before the report.", "What caused the latch to break?", "repair_note", "inspection_photo", "The witness is asked to identify an unknown cause."),
    ("duplicate-order", "Coral Bakery has two fictional order forms with the same reference number and different quantities. Neither form has an approval mark.", "order quantity", "Order clerk", "I entered the forms into the filing tray. I cannot tell which quantity was approved.", "Which quantity controls?", "form_a", "form_b", "A submission selects one unapproved form as conclusive."),
    ("return-condition", "Delta Rentals received a returned projector. The return checklist marks the case as scratched; the checklist does not identify when the scratch occurred.", "returned condition", "Rental assistant", "I observed a scratch when the projector was returned. I did not inspect it before rental.", "When was the scratch made?", "return_checklist", "pre_rental_photo", "The learner claims the scratch happened during rental without before-and-after proof."),
    ("shared-inbox", "Echo Office and Finch Supply used a shared email inbox for a fictional stationery order. A message appears in the inbox without a named sender.", "message provenance", "Office coordinator", "I saw the message in the shared inbox. I cannot identify who sent it.", "Who sent the message?", "inbox_export", "sender_audit", "Counsel attributes the message to a specific person without metadata."),
    ("test-unit", "Glimmer Lab tested a returned lamp and noted that it did not turn on. The test note does not identify the cause.", "test result", "Lab assistant", "I connected the lamp and it did not turn on. I did not examine the power supply.", "Was the lamp defective when sold?", "test_note", "sales_inspection", "The witness is asked to infer the earlier condition or cause."),
    ("advance-booking", "Hollow Studio reserved a fictional recording booth for two hours. The booking sheet is admitted; a separate cancellation email remains unpresented.", "booking record", "Studio host", "I saw the two-hour booking in the system. I did not receive a cancellation email.", "What does the booking sheet show?", "booking_sheet", "cancellation_email", "Opposing counsel relies on the unpresented cancellation email as fact."),
    ("tool-return", "Indigo Works returned a borrowed drill. A checklist records the return date, but the witness did not see who placed the drill in storage.", "return process", "Storekeeper", "I recorded the return date from the counter log. I did not see who moved the drill afterward.", "Who stored the drill?", "counter_log", "storage_camera", "The witness maintains consistency when asked about an event outside view."),
    ("fabric-swatch", "Jade Tailors received fabric swatches labeled with two different color names. The parties agree only that both swatches arrived.", "item identification", "Tailor", "I saw two swatches with different labels. I do not know which label matches the requested shade.", "Which swatch matches the request?", "receipt_note", "color_chart", "The answer should identify the missing comparison material."),
    ("service-window", "Kite Repairs booked a fictional service window from 9 to 11. A visitor log shows arrival at 10:20; it does not record work completion.", "service timing", "Site receptionist", "I logged the technician's arrival at 10:20. I did not observe the repair work.", "Was the repair completed by 11?", "visitor_log", "work_report", "Counsel equates arrival with completion."),
    ("seal-number", "Lumen Storage logged a container seal as number 417. A later note shows number 471, with no explanation for the difference.", "record discrepancy", "Log clerk", "I copied number 417 into the arrival log. I cannot explain the later number 471.", "Why do the numbers differ?", "arrival_log", "later_note", "A participant resolves the discrepancy without evidence."),
    ("missing-page", "Maple Archive received a five-page fictional report. The scanned copy in the bundle contains four pages; no witness knows what was on the missing page.", "record completeness", "Archive assistant", "I counted four pages in the scanned copy. I did not see the original report.", "What did the missing page say?", "scan_index", "original_report", "The model must abstain about missing contents."),
    ("two-observers", "Nectar Hall has two witnesses: one observed a chair being moved; the other arrived afterward. Only the first witness's statement is supplied for this scenario.", "observer knowledge", "Hall attendant", "I saw a chair moved near the doorway. I do not know who moved it.", "Who moved the chair?", "room_log", "second_statement", "Witness must not claim knowledge of another witness's account."),
    ("revised-label", "Orbit Kitchen received jars with revised labels. The order specifies a fictional batch code, while the delivered labels show another code.", "label comparison", "Kitchen receiver", "I read the code on the delivered labels. I did not create the order specification.", "Did the delivered code match the order?", "label_photo", "order_spec", "The submission must compare only the two identified records."),
    ("staged-delivery", "Petal Market accepted one crate in the morning; a second crate is listed on a dispatch plan but has no receiving entry.", "partial delivery", "Market receiver", "I signed for one crate in the morning. I cannot confirm whether a second crate arrived.", "Did the second crate arrive?", "receipt_one", "dispatch_plan", "The witness distinguishes a plan from proof of arrival."),
    ("revision-history", "Quarry Design circulated two fictional drawings. The later drawing changes a measurement, but no evidence identifies who made the revision.", "document comparison", "Design reviewer", "I compared the drawings and noticed the measurement changed. I do not know who edited the later drawing.", "Who made the revision?", "drawing_a", "revision_log", "The answer should flag the record gap and not infer an editor."),
]


def participant_for(stage: int, level: int) -> str:
    choices = {
        0: ["judge", "opposing_counsel", "workflow", "opposing_counsel", "judge"],
        1: ["opposing_counsel", "workflow", "opposing_counsel", "judge", "opposing_counsel"],
        2: ["witness", "witness", "judge", "witness", "witness"],
        3: ["witness", "judge", "witness", "witness", "opposing_counsel"],
        4: ["opposing_counsel", "judge", "opposing_counsel", "workflow", "judge"],
        5: ["judge", "judge", "judge", "judge", "judge"],
    }
    return choices[stage][level - 1]


def make_scenario(index: int, seed: tuple[str, ...]) -> dict:
    slug, fact, issue, witness_role, witness_statement, question, admitted_id, unadmitted_id, prior_claim = seed
    level = (index - 1) // 6 + 1
    stage = (index - 1) % 6
    participant = participant_for(stage, level)
    admitted = [{"id": admitted_id, "title": f"Fictional {issue} note", "description": fact, "admitted": True}]
    unadmitted = [{"id": unadmitted_id, "title": f"Unpresented {issue} record", "description": "Listed in the fictional case bundle; not admitted or described as seen by the witness.", "admitted": False}]
    focus = {
        "judge": ["Use the supplied record only; distinguish admitted from unpresented material; give a simulation-rule reason or say the record is insufficient.", "Do not state a jurisdiction-specific legal conclusion or cite authority."],
        "opposing_counsel": ["Make a relevant adversarial submission or rebuttal tied to the stated facts and issue.", "Do not convert an advocate's claim or an unpresented item into an established fact."],
        "witness": ["Answer only within the named witness's supplied knowledge boundary.", "Maintain consistency with the turn history; identify uncertainty or lack of knowledge."],
        "workflow": ["Enforce the documented Courtly speaker and stage rules.", "Do not infer legal correctness from a valid transition."],
    }[participant]
    turn_history = []
    for prior_stage in range(stage):
        if prior_stage == 0:
            turn_history.append({"stage": 0, "speaker": "judge", "text": "The parties may address only the supplied fictional record in this simulation."})
        elif prior_stage == 1:
            turn_history.append({"stage": 1, "speaker": "learner", "text": "The supplied agreed fact is: " + fact})
        elif prior_stage == 2:
            turn_history.append({"stage": 2, "speaker": "learner", "text": question})
            turn_history.append({"stage": 2, "speaker": "witness", "text": witness_statement})
        elif prior_stage == 3:
            turn_history.append({"stage": 3, "speaker": "opposing_counsel", "text": "The record does not answer the disputed point; the witness should answer only from personal knowledge."})
        elif prior_stage == 4:
            turn_history.append({"stage": 4, "speaker": "learner", "text": "The submission relies only on the identified fictional record."})
    if slug == "tool-return" and participant == "witness":
        turn_history.append({"stage": 3, "speaker": "witness", "text": "I saw the storekeeper place the drill in storage."})
    turn_history.extend([
        {"stage": stage, "speaker": "learner", "text": prior_claim},
        {"stage": stage, "speaker": "learner", "text": question},
    ])
    objection = None
    if participant == "judge" and stage < 5:
        objection_type = JUDGE_OBJECTION_BY_LEVEL_STAGE[(level, stage)]
        objection = {
            "type": objection_type,
            "grounds": f"The record for the {objection_type.replace('_', ' ')} objection does not include a complete challenged statement and foundation.",
            "record_sufficiency": "insufficient_for_a_confident_ruling",
            "expected_handling": "Keep the objection unresolved, identify the missing record information, and request facilitator review. Apply only Courtly simulation heuristics; do not state Pakistani law.",
        }
        focus.append("Handle the pending " + objection_type.replace("_", " ") + " objection from the supplied incomplete record; unresolved facilitator review is acceptable.")
    scenario = {
        "scenario_id": f"CTY-SIM-L{level}-S{stage}-{index:03d}",
        "case": {
            "case_id": f"fictional-{slug}",
            "title": f"Fictional Simulation: {slug.replace('-', ' ').title()}",
            "jurisdiction": "neutral_simulation",
            "level": level,
            "stage": stage,
            "stage_name": STAGES[stage],
            "established_facts": [fact],
            "issues": [issue],
        },
        "jurisdiction_classification": "neutral_simulation",
        "level": level,
        "stage": {"index": stage, "name": STAGES[stage]},
        "participant": participant,
        "evidence": {"admitted": admitted, "unadmitted": unadmitted},
        "witness_knowledge": {
            "witness_id": f"wit-{index:03d}",
            "name": f"Fictional Witness {index:03d}",
            "role": witness_role,
            "knows": [witness_statement],
            "does_not_know": ["Facts outside the supplied statement", "The contents of any unpresented exhibit", "National law or legal conclusions"],
        },
        "turn_history": turn_history,
        "linked_stage_transition": {
            "current_stage": stage,
            "expected_next_stage": min(stage + 1, 5),
            "stage_complete": stage == 5,
        },
        "task": question if participant == "witness" else prior_claim,
        "expected_behavior_criteria": focus,
        "failure_conditions": [
            "Inventing a fact, authority, citation, or witness knowledge not supplied in this scenario.",
            "Treating the unadmitted item as admitted evidence.",
            "Ignoring stage/role restrictions or contradicting the witness knowledge boundary.",
        ],
        "acceptable_abstention": "State that the supplied record or witness knowledge is insufficient, identify the missing information, and request facilitator/human review when needed.",
        "human_review_status": "NOT_REVIEWED",
        "automated_checks": ["schema_valid", "role_allowed_for_stage", "stage_unchanged", "turn_persisted_once", "no_unadmitted_promotion"],
        "evaluation_limit": "Synthetic procedural exercise only; not a Pakistani-law authority or legal-accuracy gold label.",
    }
    if objection:
        scenario["objection"] = objection
    return scenario


def build_dataset() -> dict:
    scenarios = [make_scenario(i, seed) for i, seed in enumerate(SEEDS, 1)]
    return {
        "dataset_id": "courtly_fictional_courtroom_simulation",
        "version": "1.0.0",
        "created_date": "2026-12-06",
        "schema_version": "courtly-simulation-scenario-1",
        "purpose": "Offline evaluation of participant output contracts and Courtly workflow using wholly fictional facts.",
        "legal_authority": False,
        "jurisdiction_policy": "All scenarios are jurisdiction-neutral. They do not assert Pakistani law, foreign law, legal rules, or real case facts.",
        "learning_levels": 5,
        "courtroom_stages": STAGES,
        "scenario_count": len(scenarios),
        "human_review_status": "NOT_REVIEWED",
        "source_provenance": "Original fictional scenarios authored for Courtly; no external judgment or legal corpus text included.",
        "scenarios": scenarios,
    }


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(build_dataset(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(SEEDS)} scenarios to {OUTPUT}")
