# NEXUS Memory Core + Personality Core

## Status in this branch

This is the first integrated foundation for persistent, single-user memory on the current NEXUS 0.4.1 client/backend line. It is intentionally separate from the APK release and must pass CI and emulator checks before it is considered shipped.

### What is implemented

- A local SQLite database at `user_data_dir/nexus_memory.sqlite3`, outside the APK package.
- Legacy `memory.json` and legacy pinned facts are imported once when the SQLite store is empty.
- Explicit requests such as `Zapamiętaj: ...` are captured. A small conservative rule set also captures clearly stable preferences, goals, projects and facts.
- Detected credentials/secrets and selected sensitive categories are excluded from automatic memory capture.
- Memory retrieval runs on a worker thread and sends a bounded set of relevant records to the backend.
- A searchable memory manager supports adding, editing, deleting, clearing and JSON export.
- The complete local conversation transcript is retained in `conversations.json`; the previous 100-message truncation is removed for canonical conversation records.
- Relevant snippets can be retrieved from older conversations, including archived ones, and sent as a bounded context excerpt.
- The backend now accepts the client's memory and recalled-conversation context instead of silently ignoring the client's `memory` field.
- Personality Core v1.0 adds durable style rules for natural, direct, warm, non-moralizing communication and honest reporting of actions.

### Persistence boundaries

- Normal in-place APK updates preserve Android app-private data, so the SQLite memory database and conversation archive remain in place.
- Uninstalling the app, clearing its storage, or factory-resetting the device can remove local data. Export and backup are therefore important.
- Memory JSON export is available from the memory manager. Full conversation-archive export/restore and an encrypted backup workflow are future work.
- The app currently sends only bounded relevant memories and excerpts to the configured AI backend. It does not upload the entire local archive on every message.
- This is not a copy of an underlying ChatGPT model or hidden internal state. It is an independently maintained memory store and personality prompt.

### Verification required before release

- Backend/unit tests for memory capture, retrieval, migration, prompt injection and cross-conversation recall.
- APK build and emulator smoke on this exact branch.
- Device test: explicit memory capture, restart persistence, app update persistence, search/edit/delete/export, and recall in a new conversation.
- Confirm the deployed backend is running the matching API contract before treating memory as active in production.

## Design invariants

1. Never put personal memory into source code, APK assets, environment variables or Git commits.
2. Keep the memory database in app-private persistent storage.
3. Do not silently overwrite or discard existing legacy memory during migration.
4. Retrieval must be bounded and must not block the UI thread.
5. The user must be able to inspect, edit, export and delete saved memories.
6. Keep raw conversation history local; send only bounded excerpts needed for the current answer.
7. Do not claim that upstream model quotas, provider billing limits or device compute limits have been removed.
