# `SessionService` Responsibilities & Implementations

## 1. Core `SessionService` Responsibilities
- **Start conversations**: `create_session(...)` allocates new `Session` objects.
- **Resume conversations**: `get_session(...)` loads an existing thread by ID.
- **Save progress**: `append_event(session, event)` appends `Event` history, applies state deltas, and updates `last_update_time`.
- **List conversations**: `list_sessions(...)` enumerates active threads per `(app_name, user_id)`.
- **Clean up**: `delete_session(...)` removes finished/expired sessions and associated records.

## 2. Three ADK Implementations
| Implementation | Storage & Persistence | Requirements | Best For |
|---|---|---|---|
| `InMemorySessionService` | App RAM (**none** — lost on restart) | Nothing extra | Quick dev, local tests, examples |
| `DatabaseSessionService` | Relational DB (`sessions`, `events` tables; **persists**) | Configured DB (`PostgreSQL`, `MySQL`, `SQLite`) via `db_url` | Self-managed persistent storage |
| `VertexAiSessionService` | Managed Agent Platform API (**persists & scales**) | GCP project (`vertexai`), GCS bucket, Agent Runtime resource name/ID | Production GCP workloads integrated with Agent Platform |

## 3. Initialization Snippets
```python
from google.adk.sessions import InMemorySessionService, DatabaseSessionService

mem_service = InMemorySessionService()
db_service = DatabaseSessionService(db_url="sqlite+aiosqlite:///./my_agent_data.db")
```
