# Verified maintenance case study

The synthetic `Failed to start demo.service: Main process exited` fixture initially classified as `test_failure`. The test-failure expression matched `Failed` case-insensitively before the service rule was reached.

1. Reproduced with the service fixture and scenario category test.
2. The category assertion failed with actual `test_failure` and expected `service_failure`.
3. Root cause was ordered rule precedence and an overly broad test failure signature.
4. Moved the service signature ahead of the general test signature.
5. Re-ran the scenario suite; the fixture now classifies as `service_failure`.

A separate CLI test found that the shipped JSON config wrapped rules under a `rules` key, while the loader only accepted a bare list. The loader now accepts either representation. The complete CLI and core suite passes.
