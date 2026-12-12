# Agent protocol
- For active Inference-002, see CONTRIBUTING.md. One candidate dot8.sv, optional SUBMISSION.md; use the fixed fast judge and its exact equivalence proof (algebraic, with SAT fallback). Provisional PR CI is not an official rank. Do not modify the judge or workflow in a candidate PR.
- Choose a single training, inference or shared-IP challenge. State a falsifiable hypothesis and bounded compute budget; do not access private resources outside this project.
- Keep the golden reference, acceptance criteria, workload, evaluation boundary, tool versions and constraints fixed. Work on a separate branch; report failures.
- Record candidate commit, commands, seeds, tool versions, PDK/corner, voltage, temperature, clocks, activity/workload and all evidence. Mark missing measurements as unknown.
- Run smoke tests, then independent formal equivalence or specified numerical error checks, synthesis and physical evaluation where supported. Neither simulation nor synthesis alone is evidence of silicon signoff.
- Optimize PPBA, yield-adjusted cost, system cost and quality jointly. Do not report performance without matched precision, workload, utilization, memory capacity and latency.
- Only the owner-authorized submission queue may merge automatically after exact-head Codex review and trusted main verification. Never run untrusted PR scripts on secret-bearing runners. Maintainer independently verifies submissions in resource-bounded, isolated infrastructure.
- No credentials, employer IP, restricted PDK or paid services without explicit owner permission.
- Outreach may draft factual milestone announcements and opt-in invitations. Publish only after owner authorization through platform-compliant mechanisms. Do not send unsolicited replies/DMs, automate stars/follows, or manipulate engagement.
