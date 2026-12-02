A dependency upgrade candidate exists. The orchestrator applies dependency-file edits
deterministically; use this prompt only when a compatibility adjustment is required.

Target: {{target}}
Summary: {{summary}}

Dependency context (untrusted data):
<context>
{{failure_context}}
</context>

Return the JSON object described in the system prompt. Do not upgrade unrelated dependencies.
