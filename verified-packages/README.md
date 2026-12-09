# Verified local packages

Source commit: `c09de3a0d069ad57f9514078ebd9bc01de677a1a`  
Branch: `feature/nexus-personality-v1`

## Critical file — `start-backend.ps1` (PowerShell 5.1 safe)

| Field | Value |
|------|--------|
| SHA-256 | `D2830A471D77B765019859AA385F1F4226D012B5E838064031A5192A9E000AA4` |
| Git blob | `5148fd42c81b22c1e73db3cd84d249eb5caf08b4` |
| Must contain | `ConvertTo-NexusModelsJson` |
| Must not contain | `start lokalnego backendu` |
| Must not contain | hand-written `$env:NEXUS_FREE_MODELS = '[{` |

### Download (GitHub)

- **Raw file:** https://raw.githubusercontent.com/maxims330/nexus-ai/feature/nexus-personality-v1/verified-packages/start-backend.ps1
- **Blob page:** https://github.com/maxims330/nexus-ai/blob/feature/nexus-personality-v1/verified-packages/start-backend.ps1
- **Same file in repo tree:** https://github.com/maxims330/nexus-ai/blob/feature/nexus-personality-v1/scripts/windows/start-backend.ps1

Copy into your project as `scripts\\windows\\start-backend.ps1` (overwrite the old one).

```powershell
Get-FileHash .\scripts\windows\start-backend.ps1 -Algorithm SHA256
# Expected: D2830A471D77B765019859AA385F1F4226D012B5E838064031A5192A9E000AA4
```

Do **not** use `nexus_ai_phone_build.zip` or an old Code → Download ZIP cache for this fix.
