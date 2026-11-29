# Verified local packages

## `nexus-local-c09de3a0`

Built from commit `c09de3a0d069ad57f9514078ebd9bc01de677a1a` (`feature/nexus-personality-v1`).

### Critical check — `scripts/windows/start-backend.ps1`

| Field | Value |
|------|--------|
| SHA-256 | `D2830A471D77B765019859AA385F1F4226D012B5E838064031A5192A9E000AA4` |
| Git blob | `5148fd42c81b22c1e73db3cd84d249eb5caf08b4` |
| Must contain | `ConvertTo-NexusModelsJson` |
| Must not contain | `start lokalnego backendu` or hand-written `$env:NEXUS_FREE_MODELS = '[{` |

### Direct file (same content as in the ZIP)

- [start-backend.ps1](./start-backend.ps1) — PowerShell 5.1-safe

### ZIP package

If `nexus-local-c09de3a0.zip` is present in this folder, download it from the branch file browser or raw URL.

Do **not** use `nexus_ai_phone_build.zip` or old GitHub Code → Download ZIP caches for this fix.
