"""Shared state-key contract imported by all agents, tools, and callbacks.

Lesson 2 rule: define state keys, prefixes, and shapes in one shared module so
renames never silently break downstream agents.
"""

SESSION_USER_ID = "session_user_id"
BILLING_RESPONSE = "billing_response"

USER_NAME = "user:name"
USER_LANGUAGE = "user:language"

APP_TIER = "app:tier"

TEMP_TRACE_ID = "temp:trace_id"
TEMP_STATEMENT_SIZE = "temp:statement_size"
