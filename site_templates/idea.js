const DATA = window.DRM_DATA;
const ID = window.DRM_ID;
const idea = DATA.ideas.find(i => i.id === ID);

function loadState() {
  try { return JSON.parse(localStorage.getItem("drmMM") || "{}"); } catch (e) { return {}; }
}
const state = loadState();
state.labels = state.labels || {};
state.comments = state.comments || {};
state.tags = state.tags || {};
state.attachments = state.attachments || {};
function saveState() { localStorage.setItem("drmMM", JSON.stringify(state)); }

function labelsOf() {
  return idea.labels.map(l => ({ ...l, local: false })).concat((state.labels[ID] || []).map(l => ({ ...l, local: true })));
}
function tagsOf() { return idea.tags.concat(state.tags[ID] || []); }
function commentsOf() { return (state.comments[ID] || []).concat(idea.comments.map(c => ({ ...c, local: false }))); }
function attsOf() { return idea.attachments.concat((state.attachments[ID] || []).map(a => ({ ...a, local: true }))); }
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function now() { return new Date().toISOString().slice(0, 16).replace("T", " "); }

function render() {
  const labels = labelsOf();
  const archived = labels.some(l => { const d = DATA.labels.find(x => x.name === l.name); return d && d.is_archived === 1; });
  const root = document.getElementById("root");
  root.innerHTML = `
  <header class="panel idea-head">
    <h1>${esc(idea.title)}</h1>
    <div class="badges">
      <span class="badge">${esc(DATA.types[idea.type] || idea.type)}</span>
      ${idea.category ? `<span class="badge">${esc(idea.category)}</span>` : ""}
      <span class="badge invest">${esc(DATA.invest[idea.investment] || idea.investment)}</span>
      ${labels.map(l => `<span class="badge" style="border-color:${esc(l.color)};color:${esc(l.color)}">${esc(l.name)}</span>`).join("")}
      ${tagsOf().map(t => `<span class="badge tag" style="border-color:${esc(t.color)}66;color:${esc(t.color)}">#${esc(t.name)}</span>`).join("")}
    </div>
    <p class="summary">${esc(idea.summary)}</p>
    <div class="meta-grid muted">
      <div><b>Вложения:</b> ${esc(DATA.invest[idea.investment] || idea.investment)}${idea.investment_note ? " — " + esc(idea.investment_note) : ""}</div>
      <div><b>Доход:</b> ${esc(idea.income_forecast)}</div>
      <div><b>Первый доход:</b> ${esc(idea.time_to_money)}</div>
    </div>
  </header>
  <div class="cols">
    <div class="col-main">
      ${idea.risks.length ? `<section class="panel"><h2>Риски</h2><ul class="risks">${idea.risks.map(r => `<li>${esc(r)}</li>`).join("")}</ul></section>` : ""}
      <section class="panel"><h2>Пошаговый план</h2>
        <ol class="steps">${idea.steps.map(s => `<li class="step"><h3>${esc(s.title)}</h3><p>${esc(s.content)}</p></li>`).join("") || '<li class="muted">Шагов пока нет.</li>'}</ol>
      </section>
      <section class="panel"><h2>Файлы и схемы (${attsOf().length})</h2>
        <div class="atts">${attsOf().map(a => `<figure class="att">
          ${a.mime.startsWith("image/") ? `<a href="${esc(a.url)}" target="_blank"><img src="${esc(a.url)}" alt="${esc(a.original_name)}"></a>` : `<div class="att-icon">📎</div>`}
          <figcaption><a href="${esc(a.url)}" target="_blank">${esc(a.original_name)}</a>
          <span class="muted">${(a.size / 1024).toFixed(1)} КБ · ${esc(a.created_at)}${a.local ? " · локально" : ""}</span>
          ${a.caption ? `<span class="muted">${esc(a.caption)}</span>` : ""}</figcaption></figure>`).join("") || '<p class="muted">Файлов пока нет.</p>'}</div>
        <form class="inline-form" id="upform"><input type="file" id="upfile" multiple accept="image/*,.pdf,.txt,.md,.csv,.json,.svg">
          <button type="submit">Предпросмотр (сохранится в localStorage, если картинка до 400 КБ)</button></form>
      </section>
      <section class="panel"><h2>Комментарии (${commentsOf().length})</h2>
        ${commentsOf().map(c => `<div class="comment"><div class="muted small">${esc(c.created_at)}${c.local === false ? "" : " · локально"}</div><p>${esc(c.body)}</p></div>`).join("") || '<p class="muted">Комментариев пока нет.</p>'}
        <form class="inline-form" id="cform"><input class="grow" id="cbody" placeholder="Комментарий…" required><button type="submit">Добавить</button></form>
      </section>
    </div>
    <aside class="col-side">
      <section class="panel"><h2>Метки</h2>
        <div class="badges">${labels.length ? labels.map(l => `<span class="badge" style="border-color:${esc(l.color)};color:${esc(l.color)}">${esc(l.name)}</span>`).join("") : '<span class="muted">нет меток</span>'}</div>
        <form class="stack-form" id="lform">
          <select id="lsel"><option value="">— выбрать метку —</option>${DATA.labels.map(l => `<option value="${esc(l.name)}">${esc(l.name)}</option>`).join("")}</select>
          <input id="lnew" placeholder="…или новая метка">
          <input id="lcomment" placeholder="Комментарий к метке (необязательно)">
          <button type="submit">Поставить метку</button>
        </form>
        ${labels.length ? `<h3 class="sub">История меток</h3><ul class="history">${labels.map((l, idx) => `<li>
          <span class="badge" style="border-color:${esc(l.color)};color:${esc(l.color)}">${esc(l.name)}</span>
          <span class="muted small">${esc(l.created_at || "")}</span>
          ${l.comment ? `<div class="hcomment">${esc(l.comment)}</div>` : ""}
          ${l.local ? `<button class="delbtn" data-lid="${esc(l.lid)}">✕</button>` : ""}</li>`).join("")}</ul>` : ""}
        ${archived ? '<p class="muted small">Идея в архиве — скрыта из списка по умолчанию.</p>' : ""}
      </section>
      <section class="panel"><h2>Теги</h2>
        <div class="badges">${tagsOf().map(t => `<span class="badge tag" style="border-color:${esc(t.color)}66;color:${esc(t.color)}">#${esc(t.name)}</span>`).join("") || '<span class="muted">нет тегов</span>'}</div>
        <form class="inline-form" id="tform"><input class="grow" id="tname" placeholder="новый тег" required><button type="submit">+ тег</button></form>
      </section>
    </aside>
  </div>`;

  document.getElementById("lform").addEventListener("submit", e => {
    e.preventDefault();
    const name = document.getElementById("lnew").value.trim() || document.getElementById("lsel").value;
    if (!name) return;
    const def = DATA.labels.find(l => l.name === name);
    state.labels[ID] = state.labels[ID] || [];
    state.labels[ID].push({ lid: Date.now() + Math.random(), name, color: def ? def.color : "#7aa2f7", comment: document.getElementById("lcomment").value.trim(), created_at: now() });
    saveState(); render();
  });
  root.querySelectorAll(".delbtn").forEach(b => b.addEventListener("click", () => {
    const lid = b.dataset.lid;
    state.labels[ID] = (state.labels[ID] || []).filter(l => String(l.lid) !== String(lid));
    saveState(); render();
  }));
  document.getElementById("cform").addEventListener("submit", e => {
    e.preventDefault();
    const body = document.getElementById("cbody").value.trim();
    if (!body) return;
    state.comments[ID] = state.comments[ID] || [];
    state.comments[ID].unshift({ body, created_at: now(), local: true });
    saveState(); render();
  });
  document.getElementById("tform").addEventListener("submit", e => {
    e.preventDefault();
    const name = document.getElementById("tname").value.trim();
    if (!name) return;
    state.tags[ID] = state.tags[ID] || [];
    if (!tagsOf().some(t => t.name === name)) state.tags[ID].push({ name, color: "#7aa2f7" });
    saveState(); render();
  });
  document.getElementById("upform").addEventListener("submit", e => {
    e.preventDefault();
    const files = document.getElementById("upfile").files;
    state.attachments[ID] = state.attachments[ID] || [];
    [...files].forEach(f => {
      if (f.size > 400 * 1024 || !f.type.startsWith("image/")) {
        alert(`Файл ${f.name} показан только в этом браузере (не сохраняется): слишком большой или не картинка.`);
        return;
      }
      const r = new FileReader();
      r.onload = () => {
        state.attachments[ID].unshift({ original_name: f.name, url: r.result, mime: f.type, size: f.size, caption: "", created_at: now(), local: true });
        saveState(); render();
      };
      r.readAsDataURL(f);
    });
  });
}

if (!idea) {
  document.getElementById("root").innerHTML = '<p class="muted">Идея не найдена.</p>';
} else {
  render();
}
