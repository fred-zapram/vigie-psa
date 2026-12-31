/* Documents de projet : ajouter une image (bouton, collage, glisser-déposer) à l'endroit du curseur. */
(function () {
  "use strict";
  var texte = document.getElementById("doc-contenu"), bouton = document.querySelector("[data-image]");
  if (!texte || !bouton) return;
  var champ = document.getElementById("doc-image"), etat = document.querySelector("[data-image-etat]");
  var csrf = texte.form.querySelector("[name=csrfmiddlewaretoken]").value;

  function envoyer(fichier) {
    var corps = new FormData();
    corps.append("image", fichier, fichier.name || "capture.png");
    etat.textContent = psaTexte("Envoi de l'image…");
    fetch(bouton.dataset.image, { method: "POST", body: corps, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.erreur); return j.marque; }); })
      .then(function (marque) {
        var avant = texte.value.slice(0, texte.selectionStart), saut = !avant || /\n\n$/.test(avant) ? "" : /\n$/.test(avant) ? "\n" : "\n\n";
        texte.setRangeText(saut + marque + "\n\n", texte.selectionStart, texte.selectionEnd, "end");
        texte.focus();
        etat.textContent = psaTexte("Image insérée. Enregistrez pour la voir dans l'aperçu.");
      })
      .catch(function (e) { etat.textContent = e.message || psaTexte("Envoi impossible."); });
  }
  function image(liste) {
    return Array.prototype.find.call(liste || [], function (f) { return /^image\//.test(f.type); });
  }
  bouton.addEventListener("click", function () { champ.click(); });
  champ.addEventListener("change", function () { if (champ.files[0]) envoyer(champ.files[0]); champ.value = ""; });
  texte.addEventListener("paste", function (e) {
    var f = image(e.clipboardData.files);
    if (f && !e.clipboardData.getData("text/plain")) { e.preventDefault(); envoyer(f); }
  });
  texte.addEventListener("dragover", function (e) {
    if (Array.prototype.indexOf.call(e.dataTransfer.types, "Files") >= 0) { e.preventDefault(); texte.classList.add("depot"); }
  });
  ["dragleave", "drop"].forEach(function (n) { texte.addEventListener(n, function () { texte.classList.remove("depot"); }); });
  texte.addEventListener("drop", function (e) {
    var f = image(e.dataTransfer.files);
    if (f) { e.preventDefault(); envoyer(f); }
  });
})();
