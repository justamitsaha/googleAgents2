# Privacy Safeguards & Memory Security Controls

Five core production controls protect user data stored in sessions and memories:

1. **Enforce data isolation**: Isolate stores per user or tenant with strict ACLs so an agent serving one user cannot read another's memories.
2. **Grant user control**: Expose programmatic controls allowing users to **opt out** of memory generation and request **complete deletion** of stored personal records.
3. **Redact PII**: Strip sensitive attributes (emails, SSNs, payment numbers, phone numbers) prior to persistence.
4. **Validate & sanitize (Model Armor)**: Scan inputs before commit to block prompt-injection / **memory poisoning** attacks trying to corrupt persistent behavior.
5. **Anonymize shared memories**: Scrub user-identifying details before promoting procedural memories into cross-user shared storage.
