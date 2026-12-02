window.toast = function (msg, type) {
  var box = document.getElementById("toasts");
  if (!box) return;
  var t = document.createElement("div");
  t.className = "toast " + (type || "info");
  t.textContent = msg;
  box.appendChild(t);
  setTimeout(function () { t.classList.add("show"); }, 20);
  setTimeout(function () { t.classList.remove("show"); setTimeout(function () { t.remove(); }, 400); }, 6000);
};

(function () {
  var box = document.getElementById("toasts");
  if (box && box.getAttribute("data-behind") === "1") {
    toast("Доступна новая версия приложения — кнопка ⟳ в шапке", "warn");
  }
  var om = document.getElementById("orders-meta");
  if (om) {
    var act = om.getAttribute("data-act");
    if (act === "rejected") { toast("Заказ отклонён (скрыт из списка)", "warn"); history.replaceState(null, "", location.pathname); }
    if (act === "restored") { toast("Заказ возвращён в список", "ok"); history.replaceState(null, "", location.pathname + "?rej=1"); }
    if (act === "viewed") { toast("Заказ отмечен прочитанным", "ok"); history.replaceState(null, "", location.pathname); }
    if (act === "meta") { toast("Полки заказа сохранены", "ok"); history.replaceState(null, "", location.pathname); }
    if (om.getAttribute("data-err")) toast("Заказы: " + om.getAttribute("data-err"), "err");
    else if (om.getAttribute("data-msg")) toast("Заказы: " + om.getAttribute("data-msg"), "ok");
  }
})();

document.addEventListener("keydown", function (e) {
  if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
    var q = document.getElementById("q");
    if (q) { e.preventDefault(); q.focus(); }
  }
});

document.addEventListener("click", function (e) {
  var img = e.target.closest(".att img");
  if (!img) return;
  e.preventDefault();
  var ov = document.createElement("div");
  ov.className = "lightbox";
  var im = document.createElement("img");
  im.src = img.src;
  ov.appendChild(im);
  ov.addEventListener("click", function () { ov.remove(); });
  document.body.appendChild(ov);
});

window.applyFilters = function (form) {
  var qs = new URLSearchParams(new FormData(form)).toString();
  var url = form.getAttribute("action") + (qs ? "?" + qs : "");
  fetch(url, { headers: { "X-Requested-With": "fetch" } })
    .then(function (r) { return r.text(); })
    .then(function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html");
      ["fbtn-type", "fbtn-cat", "fbtn-inv", "fbtn-auto", "fbtn-tags", "fbtn-label"].forEach(function (id) {
        var src = doc.getElementById(id), dst = document.getElementById(id);
        if (src && dst) dst.textContent = src.textContent;
      });
      var dyn = doc.getElementById("dynamic"), live = document.getElementById("dynamic");
      if (dyn && live) live.innerHTML = dyn.innerHTML;
      history.replaceState(null, "", url);
    });
};

document.addEventListener("click", function (e) {
  var a = e.target.closest("a[data-ajax]");
  if (!a) return;
  e.preventDefault();
  fetch(a.href, { headers: { "X-Requested-With": "fetch" } })
    .then(function (r) { return r.text(); })
    .then(function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html");
      var dyn = doc.getElementById("dynamic"), live = document.getElementById("dynamic");
      if (dyn && live) live.innerHTML = dyn.innerHTML;
      history.replaceState(null, "", a.href);
    });
});

document.querySelectorAll("[data-modal-open]").forEach(function (b) {
  b.addEventListener("click", function () {
    var m = document.getElementById(b.getAttribute("data-modal-open"));
    if (m) m.classList.add("open");
  });
});
document.querySelectorAll(".modal").forEach(function (m) {
  m.addEventListener("click", function (e) { if (e.target === m) m.classList.remove("open"); });
  var c = m.querySelector(".modal-close");
  if (c) c.addEventListener("click", function () { m.classList.remove("open"); });
});
document.addEventListener("keydown", function (e) {
  if (e.key === "Escape") {
    document.querySelectorAll(".modal.open").forEach(function (m) { m.classList.remove("open"); });
  }
});

var uf = document.getElementById("upd-form");
if (uf) {
  uf.addEventListener("submit", function (e) {
    e.preventDefault();
    var st = document.getElementById("upd-status"), last = document.getElementById("upd-last"),
        loc = document.getElementById("upd-local"), rem = document.getElementById("upd-remote");
    if (st) st.textContent = "проверяю…";
    toast("Проверяю обновления…", "info");
    fetch(uf.getAttribute("action"), { method: "POST", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var s = d.st || {};
        if (loc) loc.textContent = s.local || "—";
        if (rem) rem.textContent = s.remote || "—";
        if (st) st.textContent = s.behind ? "новая версия +" + s.ahead : "актуально";
        if (last) last.textContent = d.launched
          ? "обновление запущено " + new Date().toLocaleTimeString() + " — сервер перезапустится"
          : "проверено " + new Date().toLocaleTimeString();
        if (s.error) toast("git: " + s.error, "err");
        if (d.launch_error) toast("Не удалось запустить update.bat: " + d.launch_error, "err");
        if (d.launched) {
          toast("Обновление запущено: pull + сид БД + перезапуск сервера…", "ok");
          setTimeout(function () { location.reload(); }, 12000);
        } else if (s.behind) {
          toast("Новая версия +" + s.ahead + " (только не-Windows: запустите update.bat вручную)", "warn");
        } else {
          toast("Версия актуальна (" + (s.local || "?") + ")", "ok");
        }
      })
      .catch(function () {
        if (last) last.textContent = "обновление запущено — обновите страницу через ~10 сек";
        toast("Сервер перезапускается… страница обновится сама", "warn");
        setTimeout(function () { location.reload(); }, 12000);
      });
  });
}

var orf = document.getElementById("orders-refresh-form");
if (orf) {
  orf.addEventListener("submit", function (e) {
    e.preventDefault();
    toast("Загружаю заказы с биржи…", "info");
    fetch(orf.getAttribute("action"), { method: "POST", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.ok) {
          toast(d.msg || "Заказы обновлены", "ok");
          setTimeout(function () { location.reload(); }, 1200);
        } else {
          toast("Ошибка загрузки заказов: " + (d.error || "?"), "err");
        }
      })
      .catch(function () { toast("Ошибка сети при загрузке заказов", "err"); });
  });
}

var dz = document.getElementById("dropzone");
if (dz) {
  ["dragover", "dragenter"].forEach(function (ev) {
    dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.add("over"); });
  });
  ["dragleave", "drop"].forEach(function (ev) {
    dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.remove("over"); });
  });
  dz.addEventListener("drop", function (e) {
    var files = e.dataTransfer.files;
    if (!files.length) return;
    var fd = new FormData();
    for (var i = 0; i < files.length; i++) fd.append("files", files[i]);
    fetch(dz.dataset.url, { method: "POST", body: fd }).then(function () { location.reload(); });
  });
}

// /orders: ajax filter — обновляем только ленту справа, без перезагрузки страницы
var oform = document.getElementById("orders-filter-form");
if (oform) {
  var applyOrders = function () {
    var qs = new URLSearchParams(new FormData(oform)).toString();
    var url = oform.getAttribute("action") + (qs ? "?" + qs : "");
    fetch(url, { headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.text(); })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        var w = doc.getElementById("ofeed-wrap"), live = document.getElementById("ofeed-wrap");
        if (w && live) live.innerHTML = w.innerHTML;
        history.replaceState(null, "", url);
      });
  };
  oform.addEventListener("change", function (e) {
    if (e.target && e.target.matches("input, select")) applyOrders();
  });
  oform.addEventListener("submit", function (e) { e.preventDefault(); applyOrders(); });
}
