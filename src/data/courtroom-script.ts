// ============================================================
// COURTLY — Scripted Courtroom Demo Engine & Dialogue Sequences
// ============================================================

export interface ScriptStageDialogue {
  stageIndex: number;
  stageName: string;
  stageDescription: string;
  lines: {
    speakerId: 'part-judge' | 'part-opp-counsel' | 'part-witness' | 'part-student';
    speakerName: string;
    speakerRole: string;
    text: string;
    pauseMs: number;
    recommendedAction?: string;
    isKeyMoment?: boolean;
    audioVoiceRole: 'judge' | 'opposing_counsel' | 'witness' | 'student';
  }[];
}

export const COURTROOM_SCRIPT: ScriptStageDialogue[] = [
  {
    stageIndex: 0,
    stageName: 'Preliminary Submissions',
    stageDescription: 'Introductions, hearing expectations, and identification of the key issues in this fictional case.',
    lines: [
      {
        speakerId: 'part-judge',
        speakerName: 'The Hon. Justice Robert Vance',
        speakerRole: 'Presiding Judge',
        text: 'This fictional Courtly commercial case exercise is now in session. In the matter of Henderson v Caldwell Trading Ltd (Case CL-2025-000842). Are the advocates ready to proceed?',
        pauseMs: 4000,
        isKeyMoment: true,
        audioVoiceRole: 'judge',
      },
      {
        speakerId: 'part-student',
        speakerName: 'Alex Morgan',
        speakerRole: 'Claimant Counsel (You)',
        text: 'May it please the Court, Alex Morgan appearing for the Claimant, Mr David Henderson of Henderson Precision Engineering. We are ready to proceed, Your Honour.',
        pauseMs: 4500,
        audioVoiceRole: 'student',
      },
      {
        speakerId: 'part-opp-counsel',
        speakerName: 'Eleanor Davies',
        speakerRole: 'Defendant Counsel',
        text: 'Eleanor Davies appearing for the Defendant, Caldwell Trading Ltd. The Defendant is also ready, Your Honour.',
        pauseMs: 4000,
        audioVoiceRole: 'opposing_counsel',
      },
      {
        speakerId: 'part-judge',
        speakerName: 'The Hon. Justice Robert Vance',
        speakerRole: 'Presiding Judge',
        text: 'Very well. I have reviewed the case summary and core bundle. The central dispute is whether the early termination was justified under Clause 8.1 of the Distribution Agreement. Claimant counsel, you may deliver your opening statement.',
        pauseMs: 5000,
        recommendedAction: 'Prepare to deliver opening submissions on breach of contract.',
        isKeyMoment: true,
        audioVoiceRole: 'judge',
      },
    ],
  },
  {
    stageIndex: 1,
    stageName: 'Claimant Opening Submissions',
    stageDescription: 'Setting out the legal theory, contractual obligations, and establishing the wrongful repudiation.',
    lines: [
      {
        speakerId: 'part-student',
        speakerName: 'Alex Morgan',
        speakerRole: 'Claimant Counsel (You)',
        text: 'Your Honour, the Claimant says the Defendant ended the agreement too soon. On 15 January 2024, the parties entered into an exclusive three-year distribution agreement. Henderson says it met the production benchmarks.',
        pauseMs: 5000,
        audioVoiceRole: 'student',
      },
      {
        speakerId: 'part-student',
        speakerName: 'Alex Morgan',
        speakerRole: 'Claimant Counsel (You)',
        text: 'On 20 April 2025, Caldwell ended the contract without the 14-day opportunity to remedy a breach described in Clause 8.1. We seek 145,000 currency units for claimed lost profits.',
        pauseMs: 5500,
        isKeyMoment: true,
        audioVoiceRole: 'student',
      },
      {
        speakerId: 'part-judge',
        speakerName: 'The Hon. Justice Robert Vance',
        speakerRole: 'Presiding Judge',
        text: 'Counsel, what do you say to the defence allegation that the initial delivery on 12 March 2025 was defective and gave Caldwell a reason to end the agreement?',
        pauseMs: 6000,
        recommendedAction: 'Refer to Exhibit A (Clause 4.2) and the technical inspection report.',
        isKeyMoment: true,
        audioVoiceRole: 'judge',
      },
      {
        speakerId: 'part-student',
        speakerName: 'Alex Morgan',
        speakerRole: 'Claimant Counsel (You)',
        text: 'Your Honour, the reported calibration difference was corrected within 48 hours. Clause 4.2 describes a process for minor adjustments, and the Claimant says that process preserved the agreement.',
        pauseMs: 5500,
        audioVoiceRole: 'student',
      },
    ],
  },
  {
    stageIndex: 2,
    stageName: 'Examination-in-Chief & Evidence',
    stageDescription: 'Examining Claimant witness Mr. David Henderson and tendering Exhibit A into evidence.',
    lines: [
      {
        speakerId: 'part-student',
        speakerName: 'Alex Morgan',
        speakerRole: 'Claimant Counsel (You)',
        text: 'Mr. Henderson, turning to the delivery of 12 March 2025, could you explain the steps you took upon receiving Caldwell’s notice regarding the shipment tolerance?',
        pauseMs: 5000,
        audioVoiceRole: 'student',
      },
      {
        speakerId: 'part-witness',
        speakerName: 'David Henderson',
        speakerRole: 'Claimant (Witness)',
        text: 'I immediately dispatched our senior technician to their warehouse on 13 March. We recalibrated the entire batch at our own expense within 48 hours, and Caldwell signed the inspection release form.',
        pauseMs: 6000,
        isKeyMoment: true,
        audioVoiceRole: 'witness',
      },
      {
        speakerId: 'part-student',
        speakerName: 'Alex Morgan',
        speakerRole: 'Claimant Counsel (You)',
        text: 'Your Honour, may I direct the Court to Exhibit B, the signed warehouse inspection note dated 14 March 2025?',
        pauseMs: 4500,
        recommendedAction: 'Click Tender Evidence to mark Exhibit B as admitted.',
        audioVoiceRole: 'student',
      },
      {
        speakerId: 'part-judge',
        speakerName: 'The Hon. Justice Robert Vance',
        speakerRole: 'Presiding Judge',
        text: 'Exhibit B is admitted. Ms. Davies, any objection to the documentary record?',
        pauseMs: 3500,
        audioVoiceRole: 'judge',
      },
      {
        speakerId: 'part-opp-counsel',
        speakerName: 'Eleanor Davies',
        speakerRole: 'Defendant Counsel',
        text: 'We do not challenge the document’s authenticity, Your Honour, but we dispute the witness’s interpretation of what it proves.',
        pauseMs: 4000,
        audioVoiceRole: 'opposing_counsel',
      },
    ],
  },
  {
    stageIndex: 3,
    stageName: 'Defense Cross-Examination & Objections',
    stageDescription: 'Opposing counsel cross-examines the witness; opportunities to raise evidentiary objections.',
    lines: [
      {
        speakerId: 'part-opp-counsel',
        speakerName: 'Eleanor Davies',
        speakerRole: 'Defendant Counsel',
        text: 'Mr. Henderson, isn’t it true that your manufacturing plant was suffering from chronic supply chain bottlenecks throughout early 2025, and you knew you couldn’t meet the second quarter quota?',
        pauseMs: 5500,
        recommendedAction: 'Raise Objection: Speculation / Argumentative.',
        isKeyMoment: true,
        audioVoiceRole: 'opposing_counsel',
      },
      {
        speakerId: 'part-witness',
        speakerName: 'David Henderson',
        speakerRole: 'Claimant (Witness)',
        text: 'No, that is not accurate. We had secured backup raw material inventory from our supplier.',
        pauseMs: 4000,
        audioVoiceRole: 'witness',
      },
      {
        speakerId: 'part-opp-counsel',
        speakerName: 'Eleanor Davies',
        speakerRole: 'Defendant Counsel',
        text: 'Well, somebody in your warehouse told my client’s logistics director that you were running on empty, didn’t they?',
        pauseMs: 5000,
        recommendedAction: 'Explain that the question relies on a statement from a person who is not before the Court.',
        isKeyMoment: true,
        audioVoiceRole: 'opposing_counsel',
      },
      {
        speakerId: 'part-judge',
        speakerName: 'The Hon. Justice Robert Vance',
        speakerRole: 'Presiding Judge',
        text: 'Ms Davies, the source of that statement has not been identified. Please ask this witness about matters within their own knowledge.',
        pauseMs: 5000,
        audioVoiceRole: 'judge',
      },
    ],
  },
  {
    stageIndex: 4,
    stageName: 'Closing Submissions & Mitigation',
    stageDescription: 'Synthesize the evidence, explain the claimed loss, and conclude the advocacy.',
    lines: [
      {
        speakerId: 'part-student',
        speakerName: 'Alex Morgan',
        speakerRole: 'Claimant Counsel (You)',
        text: 'Your Honour, the Claimant says the evidence shows Henderson was ready and able to perform. It argues that Caldwell ended the agreement too soon and sought another supplier.',
        pauseMs: 6000,
        isKeyMoment: true,
        audioVoiceRole: 'student',
      },
      {
        speakerId: 'part-student',
        speakerName: 'Alex Morgan',
        speakerRole: 'Claimant Counsel (You)',
        text: 'The Claimant says its claimed loss of 145,000 currency units followed from the termination. It also says it sought alternative buyers to reduce that loss.',
        pauseMs: 6000,
        audioVoiceRole: 'student',
      },
      {
        speakerId: 'part-opp-counsel',
        speakerName: 'Eleanor Davies',
        speakerRole: 'Defendant Counsel',
        text: 'Your Honour, the Defendant says the goods failed the agreed quality checks on delivery and that ending the agreement protected its customer commitments.',
        pauseMs: 5000,
        audioVoiceRole: 'opposing_counsel',
      },
    ],
  },
  {
    stageIndex: 5,
    stageName: 'Judicial Determination',
    stageDescription: 'The Hon. Justice Vance delivers oral reasons and enters judgment.',
    lines: [
      {
        speakerId: 'part-judge',
        speakerName: 'The Hon. Justice Robert Vance',
        speakerRole: 'Presiding Judge',
        text: 'I thank both counsel for their succinct oral submissions. Having considered the evidence, the Court finds that Clause 8.1 established a mandatory condition precedent requiring 14 days written notice of cure.',
        pauseMs: 6000,
        isKeyMoment: true,
        audioVoiceRole: 'judge',
      },
      {
        speakerId: 'part-judge',
        speakerName: 'The Hon. Justice Robert Vance',
        speakerRole: 'Presiding Judge',
        text: 'The record shows that notice was given and that the reported difference was corrected within 48 hours. I find for the Claimant in this fictional exercise and assess the claimed loss at 145,000 currency units.',
        pauseMs: 6000,
        isKeyMoment: true,
        audioVoiceRole: 'judge',
      },
      {
        speakerId: 'part-judge',
        speakerName: 'The Hon. Justice Robert Vance',
        speakerRole: 'Presiding Judge',
        text: 'Counsel for the Claimant presented a structured, rigorous argument with commendable mastery of contract doctrine and evidence. The Court stands adjourned.',
        pauseMs: 5000,
        recommendedAction: 'Proceed to Performance & Judicial Scorecard.',
        isKeyMoment: true,
        audioVoiceRole: 'judge',
      },
    ],
  },
];
