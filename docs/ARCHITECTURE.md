# Architecture
The CLI and local dashboard read text logs or JUnit XML, apply ordered deterministic signatures, and emit a Pydantic report with source line evidence. The first match wins. Unmatched input is explicitly marked unknown.

The dashboard uses Python's `ThreadingHTTPServer` on `127.0.0.1`. Its default JSON endpoint processes logs in memory. A separate endpoint sends a redacted excerpt to DeepSeek only when the user clicks the local dashboard's review button. JavaScript renders results with text nodes and creates JSON and Markdown downloads in the browser. Sample logs come from `samples/` in the launch directory. Quality cards read local `coverage.xml` and `junit.xml` artifacts and scan test source with the same AST policy as the CLI.

The recruiter demo build precomputes reports for synthetic samples and packages the interface as static files. It does not run the dashboard server or accept new logs.
