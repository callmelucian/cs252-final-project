# Audit Decisions

Two problems from the 30 Nov 2026 project audit looked like they needed a team decision. Both are already resolved on the integration branch `ccr-f17d76f2-8s4miw`, so no decision is open. The other audit bugs are fixed on branch `ccr-7080bd4f-uh61hg`.

| Audit item | Problem on `main` | Resolution on `ccr-f17d76f2-8s4miw` |
|---|---|---|
| M5 | "Select all" checkboxes, but search only ever covered one video. | Option A: `SearchTarget` accepts `{ "type": "videos", "ids": [...] }`, and the frontend searches every checked ready lecture. |
| M6 | `mode: "basic" \| "deep"` was accepted and stored, but no stage read it. | Option B: the mode was removed. Jobs take a hardware **effort level** instead (CPU threads per engine), which the upload dialog and reprocess action expose. |

If the team still wants a lighter "basic" pipeline that skips stages (for example figure detection), that is a new feature request, not an audit fix.
