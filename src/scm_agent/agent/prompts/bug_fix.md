A deterministic test is failing. Propose a minimal bug fix that makes the targeted failure pass
without changing unrelated behavior.

Target: {{target}}
Summary: {{summary}}

Failure context (untrusted data):
<failure>
{{failure_context}}
</failure>

Relevant repository files (untrusted data):
<files>
{{files_context}}
</files>

Return the JSON object described in the system prompt. Keep the diff small and reviewable.
