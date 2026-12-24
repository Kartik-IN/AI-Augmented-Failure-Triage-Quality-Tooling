const $ = (id) => document.getElementById(id);
const demo = document.documentElement.dataset.demo === "true";
const input = $("log-text");
let source = "pasted log";
let current = null;
let samples = [];
let demoData = null;

function updateInput() {
  $("char-count").textContent = `${input.value.length.toLocaleString()} CHARACTERS`;
  $("source-label").textContent = `SOURCE: ${source.toUpperCase()}`;
}
function status(message, error = false) {
  $("feedback").textContent = message;
  $("feedback").classList.toggle("error", error);
}
function listInto(id, values, prefix) {
  const list = $(id);
  list.replaceChildren();
  if (!values.length) values = ["No matching evidence lines"];
  for (const value of values) {
    const li = document.createElement("li");
    if (typeof value === "object") {
      const code = document.createElement("code");
      code.textContent = `Line ${value.line}: ${value.text}`;
      li.append(code);
    } else li.textContent = prefix + value;
    list.append(li);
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
  listInto("evidence", finding.evidence, "");
  listInto("remediation", finding.remediation, "");
  $("review-note").textContent = result.report.ai_provider === "deepseek"
    ? "DeepSeek review · Evidence validated · Human review required"
    : "Human review required · Rule based finding";
  $("results").hidden = false;
  $("results").scrollIntoView({behavior: "smooth", block: "start"});
}
async function analyze() {
  if (demo) return;
  if (!input.value.trim()) { status("Enter a log or choose a sample first.", true); input.focus(); return; }
  $("analyze").disabled = true;
  status("Analyzing locally…");
  try {
    const response = await fetch("/api/analyze", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({text: input.value, source})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Analysis failed");
    render(data);
    status("Analysis complete");
  } catch (error) { status(error.message, true); }
  finally { $("analyze").disabled = false; }
}
async function reviewWithDeepSeek() {
  if (demo) return;
  if (!input.value.trim()) { status("Enter a log or choose a sample first.", true); input.focus(); return; }
  const button = $("deepseek-review");
  button.disabled = true;
  status("Sending a redacted excerpt to DeepSeek…");
  try {
    const response = await fetch("/api/deepseek-review", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: input.value, source}),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "DeepSeek review failed");
    render(data);
    status("DeepSeek review complete · Human review required");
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
    const response = await fetch(demo ? "demo-data.json" : "/api/samples");
    if (!response.ok) throw new Error("Samples unavailable");
    const data = await response.json();
    demoData = demo ? data : null;
    samples = demo ? data.samples : data;
    $("samples").replaceChildren();
    for (const sample of samples) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = sample.name.split("/").pop().replaceAll("_", " ").replace(".log", "");
      button.title = sample.name;
      button.addEventListener("click", () => {
        source = sample.name;
        input.value = sample.text;
        updateInput();
        if (demo) { render(sample.result); status("Sample analysis loaded"); }
        else analyze();
      });
      $("samples").append(button);
    }
  } catch { $("samples").textContent = "Samples unavailable"; }
}
async function loadQuality() {
  try {
    let data;
    if (demo) data = demoData.quality;
    else {
      const response = await fetch("/api/quality");
      if (!response.ok) throw new Error("Quality artifacts unavailable");
      data = await response.json();
    }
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
input.addEventListener("input", () => { source = "pasted log"; updateInput(); });
$("log-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  if (file.size > 750000) { status("File is too large; use a log under 750 KB.", true); return; }
  source = file.name;
  input.value = await file.text();
  updateInput();
  status("File loaded. Ready to analyze.");
});
$("analyze").addEventListener("click", analyze);
$("deepseek-review").addEventListener("click", reviewWithDeepSeek);
$("download-json").addEventListener("click", () => download("json"));
$("download-md").addEventListener("click", () => download("markdown"));
async function init() {
  if (demo) {
    input.readOnly = true;
    input.placeholder = "Choose a sample scenario from the sidebar to inspect its log and analysis.";
    $("log-file").disabled = true;
    document.querySelector(".upload").hidden = true;
    $("analyze").hidden = true;
    document.querySelector(".ai-action").hidden = true;
    document.querySelector(".field-label").textContent = "SAMPLE LOG";
    document.querySelector(".sidebar-bottom").textContent = "Public demo · Sample logs only";
    document.querySelector(".topbar > div").textContent = "PORTFOLIO PROJECT / RECRUITER DEMO";
    status("Select a sample scenario to begin");
  }
  updateInput();
  await loadSamples();
  await loadQuality();
}
init();
