/* Documentation clients : outils de l'éditeur et lecture des secrets à la demande. */
/* Textes traduits posés par le serveur (json_script « psa-textes ») ; le français sert de clé. */
window.psaTexte = window.psaTexte || function (texte, valeurs) {
  var t = texte;
  try { var d = JSON.parse((document.getElementById("psa-textes") || {}).textContent || "{}"); t = d[texte] || texte; } catch (e) {}
  return t.replace(/%\((\w+)\)s/g, function (_, k) { return valeurs && k in valeurs ? valeurs[k] : ""; });
};
(function () {
  "use strict";
  var texte = document.getElementById("doc-contenu");
  function inserer(t) {
    if (!texte) return;
    var a = texte.selectionStart, b = texte.selectionEnd;
    texte.setRangeText(t, a, b, "end");
    texte.focus();
  }
  document.querySelectorAll("[data-inserer]").forEach(function (b) {
    b.addEventListener("click", function () { inserer(b.dataset.inserer); });
  });
  document.querySelectorAll("[data-inserer-ligne]").forEach(function (b) {
    b.addEventListener("click", function () {
      var avant = texte.value.slice(0, texte.selectionStart);
      inserer((!avant ? "" : /\n\n$/.test(avant) ? "" : /\n$/.test(avant) ? "\n" : "\n\n") + b.dataset.insererLigne + "\n\n");
    });
  });
  var trame = document.getElementById("doc-trame");
  document.querySelectorAll("[data-trame]").forEach(function (b) {
    b.addEventListener("click", function () {
      inserer((texte.value.trim() ? "\n\n" : "") + JSON.parse(trame.textContent));
    });
  });
  document.querySelectorAll("[data-secret-nouveau]").forEach(function (b) {
    b.addEventListener("click", function () {
      var cle = window.prompt(psaTexte("Clé du secret (titre de l'élément dans 1Password) :"), "");
      if (cle && /^[A-Za-z0-9_.-]+$/.test(cle)) inserer("{{secret:" + cle + "}}");
      else if (cle) window.alert(psaTexte("Lettres, chiffres, _ . - uniquement."));
    });
  });
  if (texte) {
    document.addEventListener("keydown", function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); texte.form.submit(); }
    });
  }

  /* Secrets : lus dans 1Password au clic, affichés 15 s, jamais gardés. */
  var csrf = (document.querySelector('meta[name="csrf"]') || {}).content;
  function lire(url, action) {
    var corps = new FormData(); corps.append("action", action);
    return fetch(url, { method: "POST", body: corps, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.erreur || psaTexte("Lecture impossible")); return j.valeur; }); });
  }
  document.querySelectorAll("[data-secret]").forEach(function (p) {
    var v = p.querySelector(".secret-valeur"), masque = v.textContent, minuterie;
    p.querySelector("[data-voir]").addEventListener("click", function () {
      lire(p.dataset.secret, "affichage").then(function (val) {
        v.textContent = val || "(vide)"; clearTimeout(minuterie);
        minuterie = setTimeout(function () { v.textContent = masque; }, 15000);
      }).catch(function (e) { window.alert(e.message); });
    });
    p.querySelector("[data-copier]").addEventListener("click", function () {
      lire(p.dataset.secret, "copie").then(function (val) { return navigator.clipboard.writeText(val); })
        .then(function () { var b = p.querySelector("[data-copier]"); b.textContent = psaTexte("copié"); setTimeout(function () { b.textContent = psaTexte("copier"); }, 1500); })
        .catch(function (e) { window.alert(e.message || psaTexte("Copie impossible")); });
    });
  });

  /* Plan : chaque geste est envoyé sans recharger la page ; la réponse remplace l'éditeur. */
  var enCours = false;
  function cadre() { return document.querySelector("[data-plan-cadre]"); }
  function ajuster(z) {  /* hauteur du nom, pour les navigateurs sans field-sizing */
    if (window.CSS && CSS.supports("field-sizing", "content")) return;
    z.style.height = "auto"; z.style.height = z.scrollHeight + 2 + "px";
  }
  function preparer() { cadre().querySelectorAll(".plan-nom").forEach(ajuster); }
  function poster(form, champs) {
    var corps = new FormData(form);
    Object.keys(champs).forEach(function (k) { corps.set(k, champs[k]); });
    return fetch(window.location.pathname, { method: "POST", body: corps, credentials: "same-origin",
      headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { if (!r.ok || r.redirected) throw new Error(); return r.text(); })
      .then(function (html) { return new DOMParser().parseFromString(html, "text/html"); });
  }
  function echec() { window.alert(psaTexte("Modification impossible. Rechargez la page.")); }
  function remplacer(page, geste) {
    [".entete .doc-avancement", "[data-plan-cote]", "[data-plan-cadre]"].forEach(function (q) {
      var ici = document.querySelector(q), la = page.querySelector(q);
      if (ici && la) ici.replaceWith(document.importNode(la, true));
    });
    document.querySelectorAll(".messages").forEach(function (m) { m.remove(); });
    var avis = page.querySelector(".messages");
    if (avis) cadre().prepend(document.importNode(avis, true));
    preparer();
    var ligne = cadre().dataset.point && document.getElementById(cadre().dataset.point);
    if (!ligne) return;
    ligne.scrollIntoView({ block: "nearest" });
    var nom = ligne.querySelector(".plan-nom");
    if ("nommer" in cadre().dataset) { nom.focus(); nom.select(); return; }
    var bouton = ligne.querySelector('[value^="' + geste.split(":")[0] + ':"]') || ligne.querySelector(".plan-action");
    if (bouton) bouton.focus({ preventScroll: true });
  }
  function envoyer(form, geste) {
    if (enCours) return;
    enCours = true;
    /* Un nom tout juste modifié part avant le geste. */
    (renommage ? renommer() : Promise.resolve())
      .then(function () { return poster(form, { geste: geste }); })
      .then(function (page) { remplacer(page, geste); })
      .catch(echec).finally(function () { enCours = false; });
  }
  /* Un nom s'enregistre sans redessiner l'éditeur : on peut déjà être en train d'écrire le suivant. */
  var renommage = null;
  function renommer() {
    var z = renommage; renommage = null;
    var cle = z.dataset.renommer;
    return poster(z.form, { geste: "renommer:" + cle, nom: z.defaultValue }).then(function (page) {
      if (page.querySelector(".messages .error")) { remplacer(page, "monter"); return; }
      var recu = page.querySelector('[data-renommer="' + cle + '"]');
      if (recu && z !== document.activeElement) { z.value = z.defaultValue = recu.defaultValue; ajuster(z); }
      var ici = z.closest(".plan-ligne"), la = recu && recu.closest(".plan-ligne");
      if (ici && la) ici.querySelector(".plan-actions").innerHTML = la.querySelector(".plan-actions").innerHTML;
      var ancien = z.form && cle.indexOf("titre:") === 0 && z.form.elements["ancien-" + cle.split(":").slice(1).join("-")];
      if (ancien) ancien.value = z.defaultValue;
    });
  }
  if (cadre()) {
    preparer();
    document.addEventListener("submit", function (e) {
      if (!e.target.matches("[data-plan]")) return;
      e.preventDefault();
      var b = e.submitter;
      if (!b || !b.value || (b.dataset.planConfirmer && !window.confirm(b.dataset.planConfirmer))) return;
      envoyer(e.target, b.value);
    });
    document.addEventListener("input", function (e) { if (e.target.matches(".plan-nom")) ajuster(e.target); });
    document.addEventListener("keydown", function (e) {
      if (!e.target.matches(".plan-nom")) return;
      if (e.key === "Enter") { e.preventDefault(); e.target.blur(); }
      if (e.key === "Escape") { e.target.value = e.target.defaultValue; e.target.blur(); }
    });
    document.addEventListener("focusout", function (e) {
      var z = e.target;
      if (!z.matches || !z.matches(".plan-nom") || !z.isConnected) return;
      var nom = z.value.replace(/\s+/g, " ").trim();
      if (!nom) { z.value = z.defaultValue; return; }
      if (nom === z.defaultValue) return;
      z.defaultValue = nom;
      renommage = z;
      /* Clic en cours sur un bouton du plan : son geste enverra le nom, sinon il part peu après. */
      var vers = e.relatedTarget;
      if (souris && vers && vers.name === "geste") setTimeout(function () { if (renommage === z) renommer().catch(echec); }, 600);
      else renommer().catch(echec);
    });
    var souris = false;
    document.addEventListener("pointerdown", function () { souris = true; }, true);
    document.addEventListener("pointerup", function () { souris = false; }, true);
    var enVolPlan = null;
    document.addEventListener("dragstart", function (e) {
      var p = e.target.closest && e.target.closest(".plan-poignee");
      if (!p) return;
      enVolPlan = p.parentElement;
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", enVolPlan.dataset.id);
      e.dataTransfer.setDragImage(enVolPlan, 10, 10);
    });
    var cibler = function (e) {
      var l = enVolPlan && e.target.closest && e.target.closest(".plan-ligne[data-niveau]");
      return l && l !== enVolPlan && l.dataset.niveau === enVolPlan.dataset.niveau ? l : null;
    };
    document.addEventListener("dragover", function (e) {
      document.querySelectorAll(".plan-ligne.cible").forEach(function (l) { l.classList.remove("cible"); });
      var l = cibler(e);
      if (l) { e.preventDefault(); l.classList.add("cible"); }
    });
    document.addEventListener("dragend", function () {
      enVolPlan = null;
      document.querySelectorAll(".plan-ligne.cible").forEach(function (l) { l.classList.remove("cible"); });
    });
    document.addEventListener("drop", function (e) {
      var l = cibler(e);
      if (!l) return;
      e.preventDefault();
      envoyer(l.closest("form"), "poser:" + l.dataset.niveau + ":" + enVolPlan.dataset.id + ":" + l.dataset.id);
    });
  }
})();
