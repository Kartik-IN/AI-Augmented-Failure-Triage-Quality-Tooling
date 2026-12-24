# DeepSeek response validation

DeepSeek is the sole analysis engine. The server numbers and redacts each log line before sending it to the Chat Completions API in JSON output mode. The response must contain category, severity, confidence, summary, up to ten evidence line numbers, and one to five remediation steps. Pydantic validates the types and bounds. A non-unknown finding must cite at least one actual source line. Citations to nonexistent lines are rejected; real cited lines are copied from the source log into the report. A malformed or incomplete response returns an error without exposing raw model output to the visitor.

The model can still make incorrect inferences, cite a real but irrelevant line, or produce an unsafe recommendation. The report explicitly requires human review. No suggested command is executed. Automated tests use mocked DeepSeek responses; they do not incur API charges.
