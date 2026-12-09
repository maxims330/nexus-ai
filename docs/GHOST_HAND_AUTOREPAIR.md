# NEXUS AutoRepair deployment requirements

The AutoRepair pipeline is intentionally fail-closed. It can diagnose and prepare a patch in an isolated Git worktree, but it will not publish a repair branch unless the backend has a writable Git checkout and a GitHub token.

## Render environment

`render.yaml` sets `NEXUS_GHOST_WORKSPACE=.` so Ghost Hand turns on against the deployed checkout after Blueprint/sync. For publishing repair branches also set:

- `NEXUS_GITHUB_REPOSITORY=maxims330/nexus-ai` (already in Blueprint)
- `NEXUS_GITHUB_TOKEN=<fine-grained GitHub token>`

Create the token in GitHub Settings → Developer settings → Fine-grained personal access tokens. Limit it to the private `maxims330/nexus-ai` repository and grant **Contents: Read and write**. The token is used only by the backend to push a tested repair branch. Do not put it in the Android app, source code, or chat.

After saving the variables, redeploy the backend. The `/health` response exposes only boolean readiness fields; it never returns the token.

## GitHub Actions

The repository workflow requires Actions to be enabled and the workflow token to have repository contents write permission. The workflow:

1. runs the backend regression suite;
2. builds the Android APK;
3. verifies the package ID, storage permissions, signature, and APK contents;
4. uploads the artifact;
5. for a real `ghost-hand-*` repair branch, publishes `nexus-ai.apk` as a GitHub Release asset.

The direct browser download URL is:

`https://github.com/maxims330/nexus-ai/releases/download/nexus-autorepair-<commit-sha>/nexus-ai.apk`

It becomes active only after the release step succeeds. CI validation branches beginning `ghost-hand-ci-` never publish releases.

## Runtime prerequisites

The Render service must run from an allowed Git branch and retain the repository's `.git` metadata so Git worktrees can be created. The currently allowed base branches are declared in `nexus_ghost/controller.py`. If `/health` reports `autorepair_ready: false`, check `git_workspace_available`, `git_branch_allowed`, `git_branch`, and `github_publish_configured` before testing AutoRepair.

No repair is pushed to `main` or production directly. A patch is applied and tested in a separate branch first. The APK release is built from that branch.
