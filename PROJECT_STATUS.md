# Project status

The offline CLI, evidence reports, configurable JSON and restricted YAML rules, JUnit and coverage XML readers, AST quality checks, mock validation and optional Claude transport are implemented. GitLab, Jenkins and Docker configurations are included.

Local verification on Python 3.14.3 passed 27 tests with 91.43% statement coverage and Ruff. The installed CLI generated Markdown and JSON reports and validated JSON. Editable installation succeeded using a clean temporary directory.

Live Claude calls, Docker builds and remote CI execution have not been verified. The YAML reader supports the documented restricted schema. XML evidence references use normalized rows. Review the security guidance before sharing reports or opting into external AI.
