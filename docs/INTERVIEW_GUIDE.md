# Interview guide
- Why preserve line numbers? They make each observation auditable against source logs.
- Why allow unknown findings? It avoids overstating model confidence when the log is inconclusive.
- How would you debug a systemd failure? Inspect unit status and journal context, identify the earliest actionable error, verify permissions/configuration, then test a focused correction.
- How do regression tests help? They preserve the observed failure as executable evidence after a fix.
- How should AI output be handled? Treat logs as untrusted, require opt-in, validate cited evidence, and require human review.
