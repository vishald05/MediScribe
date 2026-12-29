# Phase 5 · Marathi mention review

Use the fictional development examples in [Phase 4](PHASE4.md) to reproduce text-only checks.

## Review procedure

1. Compare each row with the source clip and both transcript cards, including agreements. Original model evidence lists model, role, clip prefix, phrase, status, duration and character range. Ranges are zero-based Unicode code points in the original transcript with an exclusive end. The source link uses the full clip ID. No audio timestamps are estimated.
2. Check status, duration, omission and uncertainty flags. Repeated occurrences are matched in transcript order within one clip, speaker role and symptom. When counts differ, the shorter sequence is aligned to an ordered subset favoring status and duration matches. A gap indicates an unmatched extraction. It does not establish which model was right.
3. Correct status or duration, reject a finding, or restore it. IndicConformer-only rows start pending. Choose **Add to draft** or **Reject**. For a wrong symptom name, reject the row and add the correct one. A reviewer addition requires a processed clip, a vocabulary term and a phrase heard in that clip. Its role comes from the clip, its source is reviewer and transcript offsets remain empty. It starts unclear.
4. A standalone short patient reply such as नाही cannot identify the symptom. Review context, add a supported finding manually if appropriate and dismiss the unresolved reply. Pending rows block approval. Doctor turns, questions, rejected rows and unresolved replies stay out of the patient note. Approval is a single reviewer decision covering all rows, including agreements. The software cannot verify whether a reviewer actually listened.
5. Save and reopen to check the result. The API rebuilds evidence from stored transcripts independently of edits. A model edit is keyed to the exact transcript, clip, role, model, symptom and occurrence span. Reprocessing resets approval. Changed transcript text invalidates prior model edits rather than transferring them to a different mention. Reviewer additions persist while the source clip remains processed. Older saves without positions can restore an edit only on a unique phrase match and require fresh approval.

## Remaining limitations

- The development probe “दीड दिवसांपासून ताप आहे.” detects fever but misses the fractional duration. Number words cover one through ten. Review unusual units and ranges.
- In “ताप आहे, नाही, खोकला आहे.” the isolated correction can still leave both findings reported. Resolve the intended correction by listening. The system preserves repeated mentions rather than selecting a definitive history.
- “ताप दोन दिवस नाही तीन दिवस आहे.” is flagged unclear with no duration. Reviewers must resolve the competing durations. Shared predicates, punctuation-free speech, unfamiliar spellings and reordered repeated mentions can still be ambiguous.
- Speaker identity is limited to the assigned role per clip. No diarization, cross-clip attribution, automatic diagnosis or inferred timing is performed. Agreements can share errors. Review flags describe differences and uncertainty rather than verified errors.
