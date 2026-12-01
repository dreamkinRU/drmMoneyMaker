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
