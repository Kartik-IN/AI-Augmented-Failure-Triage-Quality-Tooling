const $ = (id) => document.getElementById(id);
const input = $("log-text");
let source = "pasted log";
let current = null;

function updateInput() {
  $("char-count").textContent = `${input.value.length.toLocaleString()} / 20,000 CHARACTERS`;
  $("source-label").textContent = `SOURCE: ${source.toUpperCase()}`;
}

function clearResult() {
  current = null;
  $("results").hidden = true;
}

function status(message, error = false) {
  $("feedback").textContent = message;
  $("feedback").classList.toggle("error", error);
}

function fillList(id, values, evidence = false) {
  const list = $(id);
  list.replaceChildren();
  if (!values.length) values = ["No cited lines"];
  for (const value of values) {
    const item = document.createElement("li");
    if (evidence && typeof value === "object") {
      const code = document.createElement("code");
      code.textContent = `Line ${value.line}: ${value.text}`;
      item.append(code);
    } else item.textContent = value;
    list.append(item);
  }
}

function render(result) {
  current = result;
  const finding = result.report.finding;
  $("category").textContent = finding.category.replaceAll("_", " ");
  $("severity").textContent = finding.severity;
  $("severity").className = `severity-${finding.severity}`;
  $("confidence").textContent = `${Math.round(finding.confidence * 100)}%`;
  $("summary").textContent = finding.summary;
  fillList("evidence", finding.evidence, true);
  fillList("remediation", finding.remediation);
  $("results").hidden = false;
  $("results").scrollIntoView({behavior: "smooth", block: "start"});
}

async function analyze() {
  if (!input.value.trim()) { status("Enter a log or select a sample.", true); input.focus(); return; }
  if (input.value.length > 20000) { status("Log exceeds 20,000 characters.", true); return; }
  if (!$("consent").checked) { status("Confirm permission to send this log to DeepSeek.", true); return; }
  const button = $("analyze");
  button.disabled = true;
  status("DeepSeek is analyzing the log…");
  try {
    const response = await fetch("/api/analyze", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: input.value, source, consent: true}),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Analysis failed");
    render(data);
    status("Analysis complete · Human review required");
  } catch (error) { status(error.message, true); }
  finally { button.disabled = false; }
}

function download(format) {
  if (!current) return;
  const name = `triage-${current.report.finding.category}.${format === "json" ? "json" : "md"}`;
  const content = format === "json" ? JSON.stringify(current.report, null, 2) : current.markdown;
  const blob = new Blob([content], {type: format === "json" ? "application/json" : "text/markdown"});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = name; document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function loadSamples() {
  try {
    const response = await fetch("/api/samples");
    if (!response.ok) throw new Error("Samples unavailable");
    const samples = await response.json();
    $("samples").replaceChildren();
    for (const sample of samples) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = sample.name.split("/").pop().replaceAll("_", " ").replace(".log", "");
      button.title = sample.name;
      button.addEventListener("click", () => {
        source = sample.name;
        input.value = sample.text;
        $("consent").checked = false;
        updateInput(); clearResult();
        status("Sample loaded. Confirm permission, then analyze.");
        input.scrollIntoView({behavior: "smooth", block: "center"});
      });
      $("samples").append(button);
    }
  } catch { $("samples").textContent = "Samples unavailable"; }
}

async function loadQuality() {
  try {
    const response = await fetch("/api/quality");
    if (!response.ok) throw new Error("Quality unavailable");
    const data = await response.json();
    $("coverage").textContent = data.coverage_percent === null ? "Unavailable" : `${data.coverage_percent.toFixed(1)}%`;
    if (data.test_results) {
      const t = data.test_results;
      $("test-results").textContent = `${t.tests - t.failures - t.errors - t.skipped} / ${t.tests} passed`;
      $("test-detail").textContent = `${t.failures} failed · ${t.errors} errors · ${t.skipped} skipped`;
    } else $("test-results").textContent = "Unavailable";
    $("quality-scan").textContent = data.issues.length ? `${data.issues.length} finding(s)` : "Passed";
    $("quality-detail").textContent = data.issues.length ? data.issues.join(" · ") : `${data.test_files} test files · no policy findings`;
  } catch { $("quality-detail").textContent = "Quality status unavailable"; }
}

input.addEventListener("input", () => { source = "pasted log"; updateInput(); clearResult(); });
$("log-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  if (file.size > 20000) { status("File is too large; use a text log under 20 KB.", true); return; }
  source = file.name;
  input.value = await file.text();
  $("consent").checked = false;
  updateInput(); clearResult();
  status("File loaded. Confirm permission, then analyze.");
});
$("analyze").addEventListener("click", analyze);
$("download-json").addEventListener("click", () => download("json"));
$("download-md").addEventListener("click", () => download("markdown"));
updateInput(); loadSamples(); loadQuality();
