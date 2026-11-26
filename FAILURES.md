# Failure & Incident Log: "The Two Medicines" (ሁለቱ መድኃኒቶች)

This log records bugs, generation failures, content-filter rejections, rate limits, and audio/visual defects encountered during production.

> [!NOTE]
> Record failures honestly to establish reproducible mitigations. Do not delete resolved failures; document their resolution.

---

## Failure Entry Template

```markdown
### FAIL-XXX: [Short Summary of Failure]

- **Date:** YYYY-MM-DD
- **Pipeline Stage:** [validation | script | narration | music | keyframes | shots | assemble]
- **Shot ID:** [e.g. shot_03 | global]
- **Severity:** [Low | Medium | High | Blocker]

#### 1. Error Message / Manifestation
[Paste raw error message, CLI traceback, or description of the audio/visual anomaly.]

#### 2. Root Cause Analysis
[Technical explanation of why the failure occurred (e.g. schema violation, API timeout, safety filter trigger, missing font).]

#### 3. Resolution / Mitigation
[Steps taken to fix or circumvent the problem.]

#### 4. Status
- **Resolved:** [Yes | No | Under Investigation]
- **Verification Commit / Run ID:** [Link or ID]
```

---

## Failure Log Register

| Failure ID | Date | Stage | Severity | Summary | Root Cause | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| *No incidents recorded yet* | - | - | - | - | - | - |
