const DATA = window.DRM_DATA;
const p = new URLSearchParams(location.search);

function loadState() {
  try { return JSON.parse(localStorage.getItem("drmMM") || "{}"); } catch (e) { return {}; }
}
const state = loadState();
state.labels = state.labels || {};
state.tags = state.tags || {};

function saveState() { localStorage.setItem("drmMM", JSON.stringify(state)); }

function ideaById(id) { return DATA.ideas.find(i => i.id === id); }
function labelsOf(id) {
  const seed = ideaById(id).labels.map(l => ({ ...l, local: false }));
  const loc = (state.labels[id] || []).map(l => ({ ...l, local: true }));
  return seed.concat(loc);
}
function isArchived(id) {
  return labelsOf(id).some(l => { const d = DATA.labels.find(x => x.name === l.name); return d && d.is_archived === 1; });
}
function tagsOf(id) { return ideaById(id).tags.concat(state.tags[id] || []); }
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

const f = {
  q: (p.get("q") || "").toLowerCase(),
  type: p.get("type") || "",
  category: p.get("category") || "",
  invest: p.get("invest") || "",
  auto: p.get("automation") || "",
  label: p.get("label") || "",
  showArchived: p.get("show_archived") === "1",
  sort: p.get("sort") || "new",
  tags: p.getAll("tag"),
};

function fillSelect(id, entries, allLabel) {
  const el = document.getElementById(id);
  el.innerHTML = `<option value="">${allLabel}</option>` + entries.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("");
  el.value = f[id === "type" ? "type" : id === "show_archived" ? "" : id] || "";
}

fillSelect("type", Object.entries(DATA.types), "Тип: все");
document.getElementById("type").value = f.type;
const cats = [...new Set(DATA.ideas.map(i => i.category).filter(Boolean))].sort();
fillSelect("category", cats.map(c => [c, c]), "Категория: все");
document.getElementById("category").value = f.category;
fillSelect("invest", Object.entries(DATA.invest), "Вложения: все");
document.getElementById("invest").value = f.invest;
fillSelect("automation", Object.entries(DATA.automation || {}), "Автоматизация: все");
document.getElementById("automation").value = f.auto;
fillSelect("label", [["archived", "Только в архиве"], ...DATA.labels.map(l => [l.name, l.name])], "Метка: все");
document.getElementById("label").value = f.label;
fillSelect("sort", [["new", "Сначала новые"], ["old", "Сначала старые"], ["title", "По названию"], ["invest", "По вложениям"]], "Сортировка");
document.getElementById("sort").value = f.sort;

document.getElementById("q").value = p.get("q") || "";
document.getElementById("show_archived").checked = f.showArchived;
const tagrow = document.getElementById("tagrow");
for (const t of DATA.tags) {
  const lab = document.createElement("label");
  lab.className = "chip";
  lab.innerHTML = `<input type="checkbox" value="${esc(t.name)}" ${f.tags.includes(t.name) ? "checked" : ""}> <span class="dot" style="background:${esc(t.color)}"></span>${esc(t.name)}`;
  tagrow.appendChild(lab);
}

function applyFilters() {
  const q = document.getElementById("q").value.trim().toLowerCase();
  const type = document.getElementById("type").value;
  const category = document.getElementById("category").value;
  const invest = document.getElementById("invest").value;
  const auto = document.getElementById("automation").value;
  const label = document.getElementById("label").value;
  const showArchived = document.getElementById("show_archived").checked;
  const sort = document.getElementById("sort").value;
  const tags = [...tagrow.querySelectorAll("input:checked")].map(i => i.value);
  const np = new URLSearchParams();
  if (q) np.set("q", q);
  if (type) np.set("type", type);
  if (category) np.set("category", category);
  if (invest) np.set("invest", invest);
  if (auto) np.set("automation", auto);
  if (label) np.set("label", label);
  if (showArchived) np.set("show_archived", "1");
  if (sort !== "new") np.set("sort", sort);
  tags.forEach(t => np.append("tag", t));
  history.replaceState(null, "", "?" + np.toString());
  render(q, type, category, invest, auto, label, showArchived, sort, tags);
}

function render(q, type, category, invest, auto, label, showArchived, sort, tags) {
  let list = DATA.ideas.filter(i => {
    if (q && !(i.title + " " + i.summary + " " + i.investment_note).toLowerCase().includes(q)) return false;
    if (type && i.type !== type) return false;
    if (category && i.category !== category) return false;
    if (invest && i.investment !== invest) return false;
    if (auto && i.automation !== auto) return false;
    if (label === "archived" && !isArchived(i.id)) return false;
    if (label && label !== "archived" && !labelsOf(i.id).some(l => l.name === label)) return false;
    if (!showArchived && isArchived(i.id)) return false;
    if (tags.length && !tags.every(t => tagsOf(i.id).some(x => x.name === t))) return false;
    return true;
  });
  const order = { none: 0, low: 1, mid: 2, high: 3, xhigh: 4 };
  if (sort === "title") list.sort((a, b) => a.title.localeCompare(b.title, "ru"));
  else if (sort === "invest") list.sort((a, b) => (order[a.investment] ?? 99) - (order[b.investment] ?? 99) || b.id - a.id);
  else if (sort === "old") list.sort((a, b) => a.id - b.id);
  else list.sort((a, b) => b.id - a.id);
  document.getElementById("count").textContent = `Найдено: ${list.length} из ${DATA.ideas.length}`;
  document.getElementById("grid").innerHTML = list.map(i => {
    const labels = labelsOf(i.id).map(l => `<span class="badge" style="border-color:${esc(l.color)};color:${esc(l.color)}">${esc(l.name)}</span>`).join("");
    const tags = tagsOf(i.id).map(t => `<span class="badge tag" style="border-color:${esc(t.color)}66;color:${esc(t.color)}">#${esc(t.name)}</span>`).join("");
    return `<a class="card" href="idea-${i.id}.html">
      <h3>${esc(i.title)}</h3>
      <p class="muted clamp">${esc(i.summary)}</p>
      <div class="badges"><span class="badge">${esc(DATA.types[i.type] || i.type)}</span>
      ${i.category ? `<span class="badge">${esc(i.category)}</span>` : ""}
      <span class="badge invest">${esc(DATA.invest[i.investment] || i.investment)}</span>
      <span class="badge auto">${esc((DATA.automation || {})[i.automation] || i.automation || "")}</span>${labels}${tags}</div>
      <div class="meta muted">${esc(i.income_forecast)}${i.time_to_money ? " · первый доход: " + esc(i.time_to_money) : ""}</div>
    </a>`;
  }).join("") || `<p class="muted">Ничего не найдено.</p>`;
}

document.getElementById("apply").addEventListener("click", applyFilters);
document.getElementById("reset").addEventListener("click", () => { location.href = "index.html"; });
document.getElementById("q").addEventListener("keydown", e => { if (e.key === "Enter") applyFilters(); });
render(f.q, f.type, f.category, f.invest, f.auto, f.label, f.showArchived, f.sort, f.tags);
