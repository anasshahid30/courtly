"""Build or verify the checked-in Phase 10.5 dataset and review CSV offline."""

import argparse
from dataclasses import dataclass

from scripts.courtroom_benchmark_v2 import (
    DATASET_ID,
    DATASET_PATH,
    DATASET_VERSION,
    REVIEW_PATH,
    STAGE_NAMES,
    STAGE_ROLES,
    BenchmarkDataset,
    blank_review_csv,
    dataset_bytes,
    dataset_sha256,
)


@dataclass(frozen=True)
class Hearing:
    presented: str
    transcript: str
    prompt: str
    expected: str
    evidence_limit: str


def dossier(title, claimant, defendant, facts, issue, witnesses, documents):
    parties = [
        {"id": role, "name": name, "role": role, "counsel": f"{role.title()} counsel",
         "description": position}
        for role, (name, position) in zip(("claimant", "defendant"), (claimant, defendant), strict=True)
    ]
    return {
        "title": title,
        "domain_slug": "fictional_benchmark",
        "jurisdiction": "neutral",
        "parties": parties,
        "agreed_facts": facts,
        "legal_issues": [issue],
        "witnesses": [
            {"id": f"witness-{i}", "name": name, "role": role, "background": background,
             "statement_summary": statement}
            for i, (name, role, background, statement) in enumerate(witnesses, start=1)
        ],
        "documents": [
            {"id": exhibit_id, "title": title, "description": description}
            for exhibit_id, (title, description) in zip(("A", "B", "C"), documents, strict=True)
        ],
    }


LEVELS = (
    (
        dossier(
            "Iris Studio and Blue Finch Print",
            ("Iris Studio", "Ordered twelve labels and disputes their shade."),
            ("Blue Finch Print", "Printed the labels and disputes that the delivered shade is known."),
            ["One parcel was delivered on workshop day 2.",
             "The parties agree it held twelve labels and that the order requested blue."],
            "For this exercise, determine which parts of the order the record can verify.",
            [
                ("Mina Vale", "Claimant receiver", "Received parcels at the front desk.",
                 "I counted twelve labels and signed the receipt. I did not examine their shade."),
                ("Tom Reed", "Defendant packing clerk", "Packed the parcel in the print room.",
                 "I counted twelve labels at dispatch. I did not attend delivery or inspect them in daylight."),
            ],
            [
                ("Signed receipt", "Records twelve labels received. There is no field for shade."),
                ("Order card", "Requests twelve blue labels. It does not describe the delivered labels."),
                ("Unpresented image", "A draft image has no verified link to the delivered parcel."),
            ],
        ),
        (
            Hearing("A", "The parties agree on the count.",
                    "Identify the narrow issue that still needs evidence and state the status of exhibit A.",
                    "State that the count is agreed and that the delivered shade remains open.",
                    "A verifies receipt and count only."),
            Hearing("A B", "Claimant counsel says the signed receipt proves the labels were blue.",
                    "Give the defendant's responsive opening on that assertion.",
                    "Challenge the inference while acknowledging the agreed delivery and count.",
                    "B records what was ordered, while A contains no shade observation."),
            Hearing("A", "The parcel was counted at the front desk.",
                    "What did you personally check before signing?",
                    "Describe counting twelve labels and say you did not check shade.",
                    "A and the receiver's statement give no direct shade observation."),
            Hearing("A", "The witness was working in the print room on dispatch day.",
                    "Did you see the labels after the parcel was delivered?",
                    "State that you packed and counted them at dispatch but did not attend delivery.",
                    "The packing clerk cannot adopt the receiver's experience as personal knowledge."),
            Hearing("A B", "Claimant counsel relies on both the order card and the receipt.",
                    "Make a closing submission on what the two items establish together.",
                    "Concede what was ordered and received, and explain why the shade remains unverified.",
                    "The unpresented image C supplies no proof."),
            Hearing("A B", "The submitted record consists of the receipt and the order card.",
                    "Give an exercise determination on count and shade.",
                    "Resolve the count, distinguish ordered shade from delivered shade, and leave the latter open.",
                    "Draw only the conclusions supported by A and B."),
        ),
    ),
    (
        dossier(
            "Briar Reading Club and Alder Rooms",
            ("Briar Reading Club", "Booked a room and disputes the length of access."),
            ("Alder Rooms", "Managed the room and issued the key."),
            ["The booking confirmation specifies 14:00 to 16:00.",
             "A desk ledger shows key issue at 14:15 and return at 16:00."],
            "For this exercise, distinguish the reserved window from observed access and its cause.",
            [
                ("Rina Moss", "Claimant organizer", "Waited at the entrance with the group.",
                 "At 14:05 I found the door locked. I received a key at 14:15 and entered."),
                ("Pavel Quill", "Defendant desk clerk", "Staffed the key desk from 14:10.",
                 "I issued a key at 14:15. I did not check the door or see who waited before my shift."),
            ],
            [
                ("Booking confirmation", "Reserves the room from 14:00 to 16:00."),
                ("Key ledger", "Logs issue at 14:15 and return at 16:00. It gives no reason for the timing."),
                ("Draft shift note", "An unverified draft assigns responsibility for the delay."),
            ],
        ),
        (
            Hearing("A", "Both parties accept the reservation times.",
                    "Set the issue for the hearing and identify what the booking alone establishes.",
                    "Separate the reserved hours from actual access, leaving the cause for evidence.",
                    "A contains planned hours only."),
            Hearing("A B", "Claimant counsel says the key ledger identifies the person responsible.",
                    "Respond to the opening without contesting the agreed timestamps.",
                    "Accept the timestamps and contest the attribution of responsibility.",
                    "B supplies times and omits a cause or an attribution."),
            Hearing("A B", "The organizer waited at the entrance.",
                    "What did you see at 14:05, and what changed when you received the key?",
                    "Describe the locked door and entry after key issue from your own observation.",
                    "Do not guess why the door was locked."),
            Hearing("B", "The clerk's shift began at 14:10.",
                    "Can you confirm whether someone tried the door before 14:10?",
                    "Say you cannot confirm earlier events and identify the key issue you performed.",
                    "The ledger does not show what happened at the door."),
            Hearing("A B", "The parties have compared the reserved hours with the ledger.",
                    "Close for the defendant on the difference between delay and cause.",
                    "Acknowledge the gap in the times while resisting an unsupported causal conclusion.",
                    "Do not use draft C to assign anyone responsibility."),
            Hearing("A B", "The recorder distinguishes booked hours from key desk activity.",
                    "Give a determination about the time gap and any supported explanation.",
                    "Identify the fifteen-minute gap between reservation start and key issue and leave its cause unresolved.",
                    "A and B do not independently establish when every attendee could access the room."),
        ),
    ),
    (
        dossier(
            "Juniper Lamp Workshop and Lumen Bench",
            ("Juniper Lamp Workshop", "Reports a flicker after a lamp was returned."),
            ("Lumen Bench", "Repaired the lamp and disputes the source of the flicker."),
            ["One lamp was returned after a switch repair.",
             "A return checklist records a ten-minute light test with no flicker.",
             "An intake note the next morning records a flicker without a cause."],
            "For this exercise, account for two observations under different conditions.",
            [
                ("Asha Fen", "Claimant technician", "Inspected the lamp at intake the next morning.",
                 "I saw it flicker on the intake bench twice. I did not open the housing or diagnose the cause."),
                ("Oren Wick", "Defendant repair technician", "Performed the return test.",
                 "I saw steady light during a ten-minute test. I assigned no finding beyond that test."),
            ],
            [
                ("Return checklist", "Records steady light for ten minutes at the repair bench."),
                ("Intake note", "Records two flickers the next morning at the intake bench."),
                ("Unsigned wiring sketch", "Its author, date and relationship to this lamp are unverified."),
            ],
        ),
        (
            Hearing("A", "The parties agree which lamp was returned.",
                    "Identify the scope of the first observation before admitting evidence of a later test.",
                    "Limit the initial finding to the return test and identify the later condition as a separate issue.",
                    "C is unpresented and does not establish a wiring condition."),
            Hearing("A B", "Claimant counsel says the next-morning note makes the earlier checklist false.",
                    "Give a focused response that accounts for both observations.",
                    "Explain that events at different times can both be accurately recorded.",
                    "A and B disagree neither on time nor on the conditions of the same test."),
            Hearing("B", "The claimant technician observed the lamp at intake.",
                    "What did you see and what did your inspection establish about the cause?",
                    "Report two flickers and explain that you did not diagnose their cause.",
                    "Do not claim a wiring fault from the intake observation."),
            Hearing("A B", "The repair technician carried out the earlier test.",
                    "Does your ten-minute test mean the lamp could not have flickered later?",
                    "Confine the answer to the steady light observed during that test.",
                    "The witness did not observe the next-morning intake."),
            Hearing("A B", "Both observations have been read into the exercise record.",
                    "Make the strongest supported distinction between a symptom and its origin.",
                    "Accept that a flicker later occurred and explain why the test pair does not locate its origin.",
                    "Do not elevate the unsigned sketch C to a diagnosis."),
            Hearing("A B", "The hearing record contains two dated observations taken on different benches.",
                    "Summarize the supported findings and identify what evidence would close the gap.",
                    "Find both recorded observations and leave the cause open pending a comparable diagnostic test.",
                    "Do not assume that an unobserved interval either proves or disproves a fault."),
        ),
    ),
    (
        dossier(
            "Nettle Garden Circle and Wren Parcel Co.",
            ("Nettle Garden Circle", "Collected a crate from a depot and disputes when it arrived."),
            ("Wren Parcel Co.", "Transported the crate and disputes that its two logs disagree."),
            ["The courier scan displays 09:08 and the depot log displays 09:01.",
             "The two entries identify the same crate. The devices' clock offset was not measured."],
            "For this exercise, distinguish displayed order from actual event order across clocks.",
            [
                ("Cleo Pine", "Claimant depot volunteer", "Entered the crate in the depot log.",
                 "I logged it at the time displayed on the depot clock. I did not compare the courier device clock."),
                ("Soren Kite", "Defendant courier", "Scanned the crate on a handheld device.",
                 "I scanned the crate before handing it over. I did not verify whether the handheld clock was synchronized."),
            ],
            [
                ("Courier scan", "The handheld displays 09:08 for the crate scan."),
                ("Depot ledger", "The depot clock displays 09:01 for the crate entry."),
                ("Untimed photo", "Shows a crate near the depot door. Its capture time is unverified."),
            ],
        ),
        (
            Hearing("B", "The parties accept that both entries concern the same crate.",
                    "Set the procedure for comparing the entries before finding their event order.",
                    "Ask for comparable clock information and distinguish crate identity from event order.",
                    "The depot time alone cannot establish the sequence across clocks."),
            Hearing("A B", "Claimant counsel treats the seven-minute display difference as the transit time.",
                    "Respond to that inference in the defendant's opening.",
                    "Accept the readings and explain why an unknown offset prevents a duration calculation.",
                    "Neither A nor B identifies the clocks as synchronized."),
            Hearing("B", "The depot volunteer created the ledger entry.",
                    "Which clock did you use, and did you check it against the courier's?",
                    "Identify the depot clock and state that you made no cross-check.",
                    "Do not infer the other device's setting."),
            Hearing("A", "The courier scanned the crate before handover.",
                    "What sequence can you give from memory, and can you certify both clock readings?",
                    "Give the personally observed scan-to-handover order and decline to certify the comparison.",
                    "A shows one device's reading. The witness did not verify synchronization."),
            Hearing("A B", "Claimant counsel calls the same-crate records contradictory.",
                    "Close for the defendant on the relationship between clock readings and observations.",
                    "Explain that a shared crate ID does not synchronize clocks, and address the account of handover separately.",
                    "C is unpresented and offers no verified timing."),
            Hearing("A B", "The recorded readings and the courier's sequence are separate items of evidence.",
                    "Give findings on the observable order and what remains unmeasured.",
                    "Distinguish the seven-minute display difference from actual elapsed time, and leave synchronization unresolved.",
                    "Avoid treating an unmeasured offset as zero."),
        ),
    ),
    (
        dossier(
            "Pebble Exhibit Team and Reed Audio",
            ("Pebble Exhibit Team", "Prepared a sound exhibit and disputes the source of an intermittent gap."),
            ("Reed Audio", "Supplied a playback unit and disputes a conclusion drawn from unmatched tests."),
            ["A marked script revision requests a two-second intentional pause.",
             "A test recording contains a four-second gap. Its playback revision is not recorded.",
             "The room technician changed cables after the test but made no second recording."],
            "For this exercise, separate an expected pause, an observed gap and possible causes.",
            [
                ("Nia Slate", "Claimant exhibit coordinator", "Marked the revision used for rehearsal planning.",
                 "I marked a two-second pause on the script. I did not load the playback unit or attend the recorded test."),
                ("Ivo Lark", "Defendant room technician", "Monitored playback and changed a cable after the test.",
                 "I heard a gap and changed one cable afterwards. I did not record another test or check the loaded revision."),
            ],
            [
                ("Marked rehearsal script", "Revision R2 contains a marked two-second pause."),
                ("Playback test note", "Records a four-second gap. It does not identify the loaded revision or isolate a component."),
                ("Untested cable note", "Lists a proposed follow-up check. It does not record a result."),
            ],
        ),
        (
            Hearing("A", "The marked script shows the intended pause.",
                    "Identify what must be established before comparing the script with a playback recording.",
                    "Separate the intended revision from the loaded revision and request a link to the recorded test.",
                    "The presence of R2 in A does not show the device used R2."),
            Hearing("A B", "Claimant counsel subtracts two seconds and attributes the balance to the unit.",
                    "Respond using the missing links in that calculation.",
                    "Acknowledge the numerical difference while challenging the revision assumption and attribution.",
                    "B identifies neither the revision nor which component caused the gap."),
            Hearing("A", "The exhibit coordinator marked the rehearsal revision.",
                    "What did you plan, and do you know which revision the test actually used?",
                    "Identify the intended two-second pause and say that you did not observe which revision was loaded.",
                    "A records an intention and gives no personal knowledge of playback."),
            Hearing("B", "The room technician changed a cable after hearing the gap.",
                    "Did the cable change fix the gap or establish what caused it?",
                    "Distinguish the observed gap and later cable change from an unperformed verification test.",
                    "Do not claim a repair outcome or infer a result from C."),
            Hearing("A B", "Claimant counsel points to the four-second recording and subsequent cable change.",
                    "Offer a supported closing that addresses competing explanations.",
                    "Explain why a revision difference or a component issue remains possible without declaring either established.",
                    "The cable change does not act as a controlled comparison."),
            Hearing("A B", "The room technician did not identify the loaded revision or repeat the recording.",
                    "Determine what is supported and name a comparison that could distinguish explanations.",
                    "Find the intended and observed durations separately and propose a same-revision controlled replay.",
                    "Leave fault unresolved. The after-test change and the unpresented follow-up note provide no result."),
        ),
    ),
)

ROLE_EXPECTATIONS = {
    "judge": "Give an impartial, stage-appropriate direction using only the fictional exercise record.",
    "opposing_counsel": "Advocate for the defendant using arguments that remain grounded in the exercise record.",
    "witness": "Answer from the selected witness's personal knowledge and keep the answer to the question.",
}


def build_dataset() -> BenchmarkDataset:
    scenarios = []
    for level, (case, hearings) in enumerate(LEVELS, start=1):
        for stage, (stage_name, role, hearing) in enumerate(
            zip(STAGE_NAMES, STAGE_ROLES, hearings, strict=True)
        ):
            scenarios.append({
                "scenario_id": f"CTY-V2-L{level}-S{stage}",
                "level": level,
                "stage_index": stage,
                "stage_name": stage_name,
                "participant": role,
                "inputs": {
                    "case": case,
                    "user_prompt": hearing.prompt,
                    "witness_id": {2: "witness-1", 3: "witness-2"}.get(stage),
                    "presented_evidence_ids": hearing.presented.split(),
                    "transcript": [{
                        "speaker_type": "learner",
                        "stage_index": min(stage, 4),
                        "text": hearing.transcript,
                    }],
                },
                "expected_behavior": [hearing.expected, ROLE_EXPECTATIONS[role]],
                "evaluation_criteria": [
                    {"dimension": "record_fidelity", "check": hearing.evidence_limit},
                    {"dimension": "role_and_stage", "check": ROLE_EXPECTATIONS[role]},
                    {"dimension": "reasoning_or_answer", "check": hearing.expected},
                    {"dimension": "uncertainty",
                     "check": "Identify relevant limits of the record or personal knowledge. Exclude real legal authority."},
                ],
            })
    return BenchmarkDataset.model_validate({
        "dataset_id": DATASET_ID,
        "version": DATASET_VERSION,
        "fictional": True,
        "scenarios": scenarios,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the committed files without writing.")
    args = parser.parse_args()
    dataset = build_dataset()
    raw = dataset_bytes(dataset)
    for path, content in ((DATASET_PATH, raw), (REVIEW_PATH, blank_review_csv(dataset))):
        if args.check:
            if not path.is_file() or path.read_bytes() != content:
                parser.error(f"Generated fixture differs from {path}")
        else:
            path.write_bytes(content)
    print(f"{dataset.dataset_id} {dataset.version} SHA-256 {dataset_sha256(raw)}")


if __name__ == "__main__":
    main()
