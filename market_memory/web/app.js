"use strict";
const get = id => document.getElementById(id);
const metric = get("metric"), period = get("period"), cutoff = get("cutoff");
const op = get("op"), threshold = get("threshold");
let catalog, sequence = 0;
const names = {EarningsPerShareDiluted: "Diluted EPS", NetIncomeLoss: "Net income"};

function element(tag, text = "", cls = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
}
function dateLabel(day) {
  return new Date(day + "T00:00:00Z").toLocaleDateString("en-US",
    {month: "short", day: "numeric", year: "numeric", timeZone: "UTC"});
}
function money(value, unit) {
  if (value == null) return "Conflict";
  const sign = value.startsWith("-") ? "−" : "";
  const [whole, decimals] = value.replace(/^-/, "").split(".");
  const dollars = unit === "USD" || unit === "USD/shares";
  return sign + (dollars ? "$" : "") + whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")
    + (decimals ? "." + decimals : "");
}
function chip(pass) {
  if (pass == null) return element("span", "No result", "badge");
  return pass ? element("span", "✓ Pass", "badge pass") : element("span", "✕ Fail", "badge fail");
}
function panel(id, label, event, unit) {
  const top = element("div", "", "row");
  top.append(element("span", label, "small"), chip(event?.passed));
  const figure = event ? money(event.value, unit) : "—";
  const stamp = event ? "Filed " + dateLabel(event.filed) : "No earlier filing";
  get(id).replaceChildren(top, element("div", figure, "amount" + (figure.length > 8 ? " long" : "")),
    element("div", stamp, "info"));
}

function showTimeline(events, key) {
  const list = get("timeline");
  const marker = element("li", "", "boundary");
  marker.append(element("span", "Cutoff · " + dateLabel(cutoff.value)));
  list.replaceChildren();
  for (const event of events) {
    if (!event.included && !marker.parentNode) list.append(marker);
    const item = element("li", "", event.included ? "in" : "");
    const heading = element("div", "", "event-head");
    const value = element("div");
    value.append(element("b", money(event.value, key.unit)), chip(event.passed));
    heading.append(element("strong", dateLabel(event.filed)), value);
    const note = event.filed === cutoff.value ? "Same day · excluded" :
      event.included ? "Included" : "Later filing";
    const change = event.flip ? " · Screen changes" : event.value == null ? " · Conflicting values" : "";
    const sources = element("div", "", "sources");
    const links = element("div");
    for (const source of event.sources) {
      const id = source.accn;
      const link = element("a", source.form + " · " + id + " ↗" +
        (event.value == null ? " · " + money(source.value, key.unit) : ""));
      link.href = "https://www.sec.gov/Archives/edgar/data/" + key.cik + "/" +
        id.replaceAll("-", "") + "/" + id + "-index.html";
      link.target = "_blank";
      link.rel = "noopener";
      links.append(link);
    }
    const jump = element("button", "Eligible " + dateLabel(event.eligible) + " ↑");
    jump.onclick = () => {
      cutoff.value = event.eligible;
      update();
      cutoff.focus({preventScroll:true});
      get("audit").scrollIntoView({block:"start"});
    };
    sources.append(links, jump);
    item.append(heading, element("div", note + change, "event-meta"), sources);
    list.append(item);
  }
  if (!marker.parentNode) list.append(marker);
  get("count").textContent = events.length + (events.length === 1 ? " filing date" : " filing dates");
}

function render(data, key) {
  panel("before", "Before cutoff", data.before, key.unit);
  panel("latest", "Latest in data", data.latest, key.unit);
  const messages = {
    missing: ["No earlier value", "Using any value here would pull in a filing excluded by the cutoff."],
    ambiguous: ["Conflicting facts", "Inspect the accessions below. There is no unique value for an endpoint."],
    no_later: ["No later filing", "The cutoff already includes the latest matching filing in this snapshot."],
    same: ["Same result", "Both endpoints report the same value for this period."],
    changed: ["Same result, different values", "Both values fall on the same side of your rule."],
    flipped: ["The screen flips", "Using the latest figure would reverse the historical result."],
    empty: ["No match", "This snapshot has no records for the selected context."]
  };
  const [title, reason] = messages[data.status];
  const flips = data.timeline.filter(event => event.flip && !event.included);
  get("status").textContent = title;
  get("reason").textContent = reason + (flips.length ?
    " The next screen change takes effect on " + dateLabel(flips[0].eligible) + "." : "");
  get("finding").className = ["flipped", "ambiguous", "missing", "empty"].includes(data.status) ? "warn" : "";
  showTimeline(data.timeline, key);
  get("split").hidden = !catalog.demo;
  get("key").textContent = [key.issuer, "CIK " + String(key.cik).padStart(10,"0"),
    key.taxonomy + ":" + key.tag, key.unit, key.start ? key.start + " to " + key.end : "Instant " + key.end].join(" · ");
  get("api").href = key.api;
  get("scope").textContent = catalog.demo ?
    "Offline sample of Apple’s annual and final-quarter facts ending September 28, 2019 from three annual reports. To load another issuer, use --fetch CIK TAG or --input FILE at startup." :
    "This view covers only the loaded Company Concept data. The latest value means the last matching filing in that snapshot.";
  get("result").hidden = false;
}
function error(message) {
  get("result").hidden = true;
  get("error").textContent = message;
  get("error").hidden = false;
}
async function update() {
  const ticket = ++sequence;
  get("error").hidden = true;
  if (!cutoff.value || !threshold.value.trim()) {
    error("Choose a valid date and enter a threshold to run the screen.");
    return;
  }
  const params = new URLSearchParams({series: period.value, cutoff: cutoff.value,
    op: op.value, threshold: threshold.value.trim()});
  const key = catalog.series[period.value];
  try {
    const response = await fetch("/api/audit?" + params);
    const data = await response.json();
    if (ticket !== sequence) return;
    if (!response.ok) return error(data.error);
    render(data, key);
  } catch {
    if (ticket === sequence) error("Unable to load the audit. Check that the local server is running.");
  }
}
function metricId(key) {
  return JSON.stringify([key.cik, key.taxonomy, key.tag, key.unit]);
}
function setPeriods(reset = false) {
  const previous = reset ? null : catalog.series[period.value];
  period.replaceChildren();
  catalog.series.forEach((key, index) => {
    if (metricId(key) !== metric.value) return;
    const name = catalog.demo ? (key.days === 364 ? "FY 2019 · 364 days" : "Q4 2019 · 91 days") :
      key.start ? key.days + " days · " + key.end : "Instant · " + key.end;
    period.add(new Option(name, String(index)));
    if (previous && previous.start === key.start && previous.end === key.end) period.value = String(index);
  });
  suggestRule();
}
function suggestRule() {
  const key = catalog.series[period.value];
  get("unit").textContent = key.unit;
  const context = key.start ? dateLabel(key.start) + " to " + dateLabel(key.end) : "Instant on " + dateLabel(key.end);
  get("selection").textContent = (catalog.demo ? "" : key.issuer + " · " + key.tag + " · ") + context;
  if (catalog.demo) {
    const annual = key.days === 364;
    threshold.value = key.unit === "USD" ? (annual ? "50000000000" : "10000000000") : (annual ? "5" : "2");
  } else {
    threshold.value = "0";
  }
  update();
}
function reset() {
  metric.selectedIndex = 0;
  op.value = "gte";
  cutoff.value = catalog.demo ? "2020-01-01" : new Date().toISOString().slice(0, 10);
  setPeriods(true);
}
async function init() {
  catalog = await (await fetch("/api/catalog")).json();
  get("source").textContent = catalog.demo ? "SEC filings  /  Apple Inc.  /  Offline demo" : "SEC filings  /  Loaded snapshot";
  const seen = new Set();
  for (const key of catalog.series) {
    const id = metricId(key);
    if (seen.has(id)) continue;
    const label = catalog.demo ? names[key.tag] : key.taxonomy + ":" + key.tag + " · " + key.unit + " · CIK " + key.cik;
    metric.add(new Option(key.issuer + " · " + label, id));
    seen.add(id);
  }
  metric.onchange = () => setPeriods();
  period.onchange = suggestRule;
  cutoff.oninput = op.onchange = threshold.oninput = update;
  get("reset").onclick = reset;
  get("audit").onsubmit = event => { event.preventDefault(); update(); };
  reset();
}
init().catch(() => error("Unable to read the snapshot. Start the local server and refresh."));
