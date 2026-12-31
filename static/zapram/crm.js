/* Vigie PSA : comportements légers, sans dépendance. */
/* Textes traduits posés par le serveur (json_script « psa-textes ») ; le français sert de clé. */
window.psaTexte = window.psaTexte || function (texte, valeurs) {
  var t = texte;
  try { var d = JSON.parse((document.getElementById("psa-textes") || {}).textContent || "{}"); t = d[texte] || texte; } catch (e) {}
  return t.replace(/%\((\w+)\)s/g, function (_, k) { return valeurs && k in valeurs ? valeurs[k] : ""; });
};
(function () {
  "use strict";
  var jeton = (document.querySelector('meta[name="csrf"]') || {}).content || "";

  function envoyer(url, donnees) {
    var corps = new URLSearchParams(donnees);
    return fetch(url, {
      method: "POST", body: corps, credentials: "same-origin",
      headers: { "X-CSRFToken": jeton, "X-Requested-With": "fetch" }
    }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }

  /* Thème clair / sombre */
  document.querySelectorAll("[data-theme-bascule]").forEach(function (b) {
    b.addEventListener("click", function () {
      var racine = document.documentElement;
      var sombre = racine.dataset.theme
        ? racine.dataset.theme === "dark"
        : window.matchMedia("(prefers-color-scheme: dark)").matches;
      racine.dataset.theme = sombre ? "light" : "dark";
      try { localStorage.setItem("zapram-theme", racine.dataset.theme); } catch (e) {}
    });
  });

  /* Barre latérale : libellés complets ou icônes seules, mémorisé dans le navigateur */
  var bascule = document.querySelector("[data-barre-bascule]");
  if (bascule) {
    var racineB = document.documentElement;
    var bulle = document.createElement("div");
    bulle.className = "bulle-barre"; bulle.hidden = true; bulle.setAttribute("aria-hidden", "true");
    document.body.appendChild(bulle);
    var courte = function () { return racineB.dataset.barre === "courte"; };
    var etat = function () { bascule.setAttribute("aria-expanded", courte() ? "false" : "true"); };
    var basculer = function () {
      if (courte()) delete racineB.dataset.barre; else racineB.dataset.barre = "courte";
      try { localStorage.setItem("zapram-barre", courte() ? "courte" : "longue"); } catch (e) {}
      bulle.hidden = true; etat();
    };
    etat();
    bascule.addEventListener("click", basculer);
    document.addEventListener("keydown", function (e) {
      if (e.key === "[" && !e.metaKey && !e.ctrlKey && !e.altKey
          && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)
          && !document.activeElement.isContentEditable) { e.preventDefault(); basculer(); }
    });
    /* En mode icônes, une bulle donne le nom du menu au survol ou au clavier */
    var montrer = function (e) {
      var el = e.target.closest && e.target.closest(".barre [data-libelle]");
      if (!el || !courte()) return;
      var r = el.getBoundingClientRect();
      bulle.textContent = el.dataset.libelle;
      bulle.style.left = (r.right + 10) + "px"; bulle.style.top = (r.top + r.height / 2) + "px";
      bulle.hidden = false;
    };
    var cacher = function (e) {
      var el = e.target.closest && e.target.closest(".barre [data-libelle]");
      if (el && (!e.relatedTarget || !el.contains(e.relatedTarget))) bulle.hidden = true;
    };
    var barre = document.querySelector(".barre");
    barre.addEventListener("mouseover", montrer); barre.addEventListener("mouseout", cacher);
    barre.addEventListener("focusin", montrer); barre.addEventListener("focusout", cacher);
    barre.addEventListener("scroll", function () { bulle.hidden = true; });
    /* Le menu garde son défilement d'un écran à l'autre (repris dans base.html), dans cet onglet. */
    window.addEventListener("pagehide", function () {
      try { sessionStorage.setItem("zapram-barre-defilement", String(barre.scrollTop)); } catch (e) {}
    });

    /* Bord de la barre : glisser à la souris (ou flèches du clavier) pour régler la largeur, mémorisée
       dans le navigateur comme le repli. Plus étroite que MIN, la barre passe en icônes seules ; tirée
       depuis les icônes seules, elle se déplie. Double-clic : largeur d'origine. */
    var poignee = document.querySelector("[data-barre-poignee]");
    if (poignee) {
      var MIN = 200, MAX = 400, DEFAUT = 236, REPLI = 140;
      var largeur = function () {
        var l = parseInt(getComputedStyle(racineB).getPropertyValue("--barre-large"), 10);
        return l >= MIN && l <= MAX ? l : DEFAUT;
      };
      var regler = function (l) {
        l = Math.round(Math.min(MAX, Math.max(MIN, l)));
        racineB.style.setProperty("--barre-large", l + "px");
        try {
          if (l === DEFAUT) localStorage.removeItem("zapram-barre-largeur");
          else localStorage.setItem("zapram-barre-largeur", String(l));
        } catch (e) {}
        aria();
      };
      var aria = function () {
        poignee.setAttribute("aria-valuemin", courte() ? 68 : MIN);
        poignee.setAttribute("aria-valuemax", MAX);
        poignee.setAttribute("aria-valuenow", courte() ? 68 : largeur());
      };
      aria();
      bascule.addEventListener("click", aria);
      poignee.addEventListener("pointerdown", function (e) {
        if (e.button !== 0) return;
        e.preventDefault();
        poignee.setPointerCapture(e.pointerId);
        racineB.classList.add("barre-glisse"); bulle.hidden = true;
        var suivre = function (ev) {
          var x = ev.clientX;
          if (courte()) { if (x > REPLI) { basculer(); regler(x); } return; }
          if (x < REPLI) { basculer(); aria(); return; }
          regler(x);
        };
        var finir = function () {
          racineB.classList.remove("barre-glisse");
          poignee.removeEventListener("pointermove", suivre);
          poignee.removeEventListener("pointerup", finir);
          poignee.removeEventListener("pointercancel", finir);
        };
        poignee.addEventListener("pointermove", suivre);
        poignee.addEventListener("pointerup", finir);
        poignee.addEventListener("pointercancel", finir);
      });
      poignee.addEventListener("dblclick", function () { if (courte()) basculer(); regler(DEFAUT); });
      poignee.addEventListener("keydown", function (e) {
        var pas = e.shiftKey ? 48 : 16;
        if (e.key === "ArrowRight") { e.preventDefault(); if (courte()) basculer(); else regler(largeur() + pas); }
        else if (e.key === "ArrowLeft") { e.preventDefault(); if (!courte()) { if (largeur() <= MIN) basculer(); else regler(largeur() - pas); } }
        else if (e.key === "Home") { e.preventDefault(); if (courte()) basculer(); regler(DEFAUT); }
        aria();
      });
    }
  }

  /* Menus <details> : se ferment au clic ailleurs ou avec Échap */
  document.addEventListener("click", function (e) {
    document.querySelectorAll("details.menu[open], details.aide-bulle[open], .onglets-mobile details[open]").forEach(function (d) {
      if (!d.contains(e.target)) d.removeAttribute("open");
    });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") document.querySelectorAll("details[open]").forEach(function (d) { d.removeAttribute("open"); });
    if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
      var c = document.querySelector(".cherche input"); if (c) { e.preventDefault(); c.focus(); }
    }
  });

  /* Confirmation avant suppression */
  document.querySelectorAll("[data-confirmer]").forEach(function (b) {
    b.addEventListener("click", function (e) { if (!window.confirm(b.dataset.confirmer)) e.preventDefault(); });
  });

  /* Filtres : envoi dès qu'on change une liste déroulante */
  document.querySelectorAll("[data-auto]").forEach(function (s) {
    s.addEventListener("change", function () { s.form.submit(); });
  });

  /* Kanban (pipeline, tâches de projet) : glisser-déposer. data-kanban = adresse, {id} = la carte.
     Une carte peut porter sa propre adresse (data-adresse : une piste se convertit) ; elle ne se pose alors
     que sur une étape ouverte (data-ouverte). Une colonne data-figee ne reçoit rien. */
  var kanban = document.querySelector("[data-kanban]");
  if (kanban) {
    var enVol = null, origine = null, posee = false;
    var refuse = function (colonne) {
      return colonne.hasAttribute("data-figee") || (enVol.dataset.adresse && !colonne.hasAttribute("data-ouverte"));
    };
    kanban.querySelectorAll(".carte").forEach(function (carte) {
      carte.addEventListener("dragstart", function (e) {
        enVol = carte; carte.classList.add("en-vol"); posee = false;
        origine = { corps: carte.parentNode, suivante: carte.nextElementSibling };
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", carte.dataset.id);
      });
      carte.addEventListener("dragend", function () {
        carte.classList.remove("en-vol"); enVol = null;
        /* Lâchée hors d'une colonne : rien n'est enregistré, la carte revient à sa place. */
        if (!posee && origine) origine.corps.insertBefore(carte, origine.suivante);
        kanban.querySelectorAll(".survolee").forEach(function (c) { c.classList.remove("survolee"); });
      });
    });
    kanban.querySelectorAll(".colonne").forEach(function (colonne) {
      var corps = colonne.querySelector(".colonne-corps");
      colonne.addEventListener("dragover", function (e) {
        if (!enVol || refuse(colonne)) return;
        e.preventDefault(); colonne.classList.add("survolee");
        var apres = null;
        corps.querySelectorAll(".carte:not(.en-vol)").forEach(function (c) {
          var b = c.getBoundingClientRect();
          if (apres === null && e.clientY < b.top + b.height / 2) apres = c;
        });
        var vide = corps.querySelector(".colonne-vide"); if (vide) vide.hidden = true;
        corps.insertBefore(enVol, apres);
      });
      colonne.addEventListener("dragleave", function (e) {
        if (!colonne.contains(e.relatedTarget)) colonne.classList.remove("survolee");
      });
      colonne.addEventListener("drop", function (e) {
        if (!enVol || refuse(colonne)) return;
        e.preventDefault(); colonne.classList.remove("survolee"); posee = true;
        var ordre = Array.prototype.map.call(corps.querySelectorAll(".carte:not([data-adresse])"), function (c) { return c.dataset.id; });
        envoyer((enVol.dataset.adresse || kanban.dataset.kanban || "/affaires/{id}/etape/").replace("{id}", enVol.dataset.id), { etape: colonne.dataset.etape, ordre: JSON.stringify(ordre) })
          .then(function (r) { if (r.aller) window.location.href = r.aller; else window.location.reload(); })
          .catch(function () { window.location.reload(); });
      });
    });
  }

  /* Vue Tableau du pipeline : étape, commercial et clôture se changent dans la ligne. data-ligne = adresse,
     le nom du champ = le paramètre. La page se recharge : la ligne change de groupe et les totaux suivent. */
  document.querySelectorAll("[data-ligne]").forEach(function (champ) {
    var avant = champ.value, minuteur = null;
    var enregistrer = function () {
      clearTimeout(minuteur);
      if (champ.value === avant || !champ.checkValidity()) return;
      avant = champ.value;
      var donnees = {}; donnees[champ.name] = champ.value;
      champ.setAttribute("aria-busy", "true");
      envoyer(champ.dataset.ligne, donnees)
        .then(function (r) { if (r.aller) window.location.href = r.aller; else window.location.reload(); })
        .catch(function () { window.location.reload(); });
    };
    if (champ.type === "date") {
      /* Au clavier, « change » part à chaque chiffre de l'année : attendre la fin de la saisie. */
      champ.addEventListener("change", function () { clearTimeout(minuteur); minuteur = setTimeout(enregistrer, 1200); });
      champ.addEventListener("blur", enregistrer);
    } else champ.addEventListener("change", enregistrer);
  });

  /* Champs de recherche avec suggestions (espace/recherche.py). La liste vient du serveur pendant la
     frappe ; le choix pose l'identifiant dans le champ caché et envoie l'événement « recherche:choix ». */
  var compteurRecherche = 0;
  var brancherRecherche = function (boite) {
    if (boite.dataset.branchee) return;
    boite.dataset.branchee = "1";
    var champ = boite.querySelector('input[type="text"]'), liste = boite.querySelector(".recherche-liste");
    var valeur = boite.querySelector("[data-recherche-valeur]"), effacer = boite.querySelector("[data-recherche-vider]");
    var enLigne = boite.hasAttribute("data-recherche-ligne");
    var retenu = champ.value, elements = [], actif = -1, minuteur = null, numero = 0;
    var parent = boite.dataset.depend ? document.querySelector('[name="' + boite.dataset.depend + '"]') : null;

    var placer = function () {
      var r = champ.getBoundingClientRect(), bas = window.innerHeight - r.bottom, haut = bas < 220 && r.top > bas;
      var large = Math.min(Math.max(r.width, 320), window.innerWidth - 24);
      liste.style.width = large + "px";
      liste.style.left = Math.max(12, Math.min(r.left, window.innerWidth - large - 12)) + "px";
      liste.style.maxHeight = Math.min(340, (haut ? r.top : bas) - 16) + "px";
      liste.style.top = haut ? "auto" : (r.bottom + 4) + "px";
      liste.style.bottom = haut ? (window.innerHeight - r.top + 4) + "px" : "auto";
    };
    var fermer = function () {
      liste.hidden = true; actif = -1; numero++; clearTimeout(minuteur);
      champ.setAttribute("aria-expanded", "false"); champ.removeAttribute("aria-activedescendant");
    };
    var viser = function (i) {
      var options = liste.querySelectorAll('[role="option"]');
      if (!options.length) return;
      actif = (i + options.length) % options.length;
      options.forEach(function (o, k) { o.setAttribute("aria-selected", k === actif ? "true" : "false"); });
      champ.setAttribute("aria-activedescendant", options[actif].id);
      options[actif].scrollIntoView({ block: "nearest" });
    };
    var annoncer = function (texte) {
      var li = document.createElement("li"); li.className = "recherche-vide"; li.textContent = texte;
      li.setAttribute("role", "presentation"); liste.appendChild(li);
    };
    var afficher = function (resultats, texte) {
      liste.textContent = ""; elements = resultats.slice(); actif = -1;
      if (enLigne && texte) elements.push({ libre: true, texte: psaTexte("Ligne libre : « %(texte)s »", { texte: texte }), libelle: texte });
      if (!resultats.length) annoncer(parent && !parent.value && boite.dataset.parametre === "client" && boite.dataset.recherche.indexOf("/contacts/") > 0
        ? psaTexte("Choisir d'abord le client.") : psaTexte("Aucun résultat."));
      var groupe = null, base = liste.id + "_" + (++compteurRecherche);
      elements.forEach(function (e, i) {
        if (e.groupe && e.groupe !== groupe) {
          groupe = e.groupe;
          var g = document.createElement("li"); g.className = "recherche-groupe"; g.textContent = groupe;
          g.setAttribute("role", "presentation"); liste.appendChild(g);
        }
        var li = document.createElement("li"); li.setAttribute("role", "option"); li.id = base + "_" + i;
        li.dataset.i = i; li.setAttribute("aria-selected", "false");
        if (e.libre) li.className = "recherche-libre";
        var t = document.createElement("span"); t.className = "titre"; t.textContent = e.texte; li.appendChild(t);
        if (e.detail) { var d = document.createElement("span"); d.className = "detail"; d.textContent = e.detail; li.appendChild(d); }
        liste.appendChild(li);
      });
      placer(); liste.hidden = false; champ.setAttribute("aria-expanded", "true");
      if (texte && elements.length) viser(0);
    };
    var chercher = function (texte) {
      var moi = ++numero, u = new URL(boite.dataset.recherche, window.location.href);
      u.searchParams.set("q", texte);
      if (parent && parent.value) u.searchParams.set(boite.dataset.parametre, parent.value);
      fetch(u, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (d) { if (moi === numero) afficher(d.resultats || [], texte); })
        .catch(function () {
          if (moi !== numero) return;
          liste.textContent = ""; elements = []; annoncer(psaTexte("Recherche impossible. Réessayer dans un instant."));
          placer(); liste.hidden = false;
        });
    };
    var poser = function (e) {
      if (!(e && e.libre)) champ.value = retenu = e ? (e.libelle || e.texte) : "";
      else champ.value = retenu = "";
      if (valeur) { valeur.value = e ? e.id : ""; valeur.dispatchEvent(new Event("change", { bubbles: true })); }
      if (effacer) effacer.hidden = !champ.value;
      fermer();
      boite.dispatchEvent(new CustomEvent("recherche:choix", { bubbles: true, detail: e }));
    };
    champ.addEventListener("input", function () {
      clearTimeout(minuteur);
      minuteur = setTimeout(function () { chercher(champ.value.trim()); }, 180);
    });
    champ.addEventListener("focus", function () { champ.select(); });
    champ.addEventListener("click", function () { if (liste.hidden) chercher(champ.value === retenu ? "" : champ.value.trim()); });
    champ.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (liste.hidden) chercher(champ.value === retenu ? "" : champ.value.trim());
        else viser(actif + (e.key === "ArrowDown" ? 1 : -1));
      } else if (e.key === "Enter") {
        if (!liste.hidden) { e.preventDefault(); if (actif >= 0) poser(elements[actif]); }
        else if (champ.value.trim() !== retenu) { e.preventDefault(); chercher(champ.value.trim()); }
      } else if (e.key === "Escape" && !liste.hidden) { e.stopPropagation(); fermer(); }
    });
    champ.addEventListener("blur", function () {
      // Texte tapé sans rien choisir : on revient au dernier choix ; champ vidé : plus de choix.
      fermer();
      if (!champ.value.trim() && retenu) poser(null);
      else champ.value = retenu;
    });
    liste.addEventListener("mousedown", function (e) { e.preventDefault(); });
    liste.addEventListener("click", function (e) {
      var li = e.target.closest('[role="option"]'); if (li) poser(elements[li.dataset.i]);
    });
    if (effacer) effacer.addEventListener("click", function () { poser(null); champ.focus(); });
    // Le champ dont on dépend change (autre client) : l'ancien choix ne vaut plus.
    if (parent) parent.addEventListener("change", function () { if (champ.value) poser(null); });
    boite.fermerRecherche = fermer; boite.placerRecherche = placer; boite.poserRecherche = poser;
  };
  document.querySelectorAll("[data-recherche]").forEach(brancherRecherche);
  window.addEventListener("scroll", function (e) {
    document.querySelectorAll(".recherche-liste:not([hidden])").forEach(function (l) {
      if (e.target !== l) l.parentNode.placerRecherche();
    });
  }, true);
  window.addEventListener("resize", function () {
    document.querySelectorAll(".recherche-liste:not([hidden])").forEach(function (l) { l.parentNode.fermerRecherche(); });
  });

  /* Quantités et prix : tout le contenu est sélectionné en entrant dans le champ, pour que la frappe
     remplace la valeur au lieu de s'y ajouter. */
  document.addEventListener("focusin", function (e) {
    var c = e.target;
    if (!c.matches || !c.matches('input[inputmode="decimal"], input[type="number"], input.champ--nombre') || c.readOnly) return;
    c.select();
    // Le relâchement du clic qui a donné le focus effacerait la sélection.
    c.addEventListener("mouseup", function (ev) { ev.preventDefault(); }, { once: true });
  });
  document.addEventListener("focusout", function (e) {
    if (e.target.matches && e.target.matches('input[type="number"]')) e.target.dispatchEvent(new Event("mouseup"));
  });

  /* Précisions d'une ligne : la zone grandit avec le texte */
  var grandir = function (z) { z.style.height = "auto"; z.style.height = (z.scrollHeight + 2) + "px"; };
  document.addEventListener("input", function (e) { if (e.target.matches && e.target.matches("[data-precisions]")) grandir(e.target); });
  var grandirTout = function () { document.querySelectorAll("[data-precisions]").forEach(function (z) { if (z.value) grandir(z); }); };
  grandirTout();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(grandirTout);
  window.addEventListener("resize", grandirTout);

  /* Article vendu à l'unité : la quantité n'accepte pas de virgule (contrôlé aussi par le serveur) */
  var controlerEntier = function (tr) {
    var q = tr.querySelector('[name$="-quantite"]'), td = q.closest("td"), entier = td.hasAttribute("data-entier");
    q.step = entier ? "1" : "any";
    var faux = entier && q.value !== "" && parseFloat(q.value.replace(",", ".")) % 1 !== 0;
    var alerte = td.querySelector("[data-alerte-entier]");
    if (faux && !alerte) {
      td.querySelectorAll(".message-erreur").forEach(function (m) { m.remove(); });
      alerte = document.createElement("div"); alerte.className = "message-erreur"; alerte.dataset.alerteEntier = "";
      alerte.setAttribute("role", "status");
      alerte.textContent = psaTexte("Unités entières seulement."); td.appendChild(alerte);
    } else if (!faux && alerte) { alerte.remove(); }
    if (faux) q.setAttribute("aria-invalid", "true"); else q.removeAttribute("aria-invalid");
  };
  var poserEntier = function (tr, entier) {
    tr.querySelector('[name$="-quantite"]').closest("td").toggleAttribute("data-entier", !!entier);
    controlerEntier(tr);
  };
  var ajouterLigne = function (modeleId, tbody, brancher) {
    var total = document.querySelector('[name="lignes-TOTAL_FORMS"]');
    tbody.insertAdjacentHTML("beforeend", document.getElementById(modeleId).innerHTML.replace(/__prefix__/g, total.value));
    total.value = parseInt(total.value, 10) + 1;
    var tr = tbody.lastElementChild;
    tr.querySelectorAll("[data-recherche]").forEach(brancherRecherche);
    brancher(tr); tr.querySelector(".recherche input[type=text]").focus();
  };

  /* Lignes de contrat : l'article remplit la ligne ; le cadenas ouvre le prix à la modification */
  var lignesContrat = document.querySelector("[data-lignes-contrat]");
  if (lignesContrat) {
    var brancherContrat = function (tr) {
      var c = function (nom) { return tr.querySelector('[name$="-' + nom + '"]'); };
      var prix = c("prix_mensuel"), verrou = tr.querySelector("[data-verrou]"), etiquette = verrou.closest("label");
      var initial = prix.value;
      controlerEntier(tr);
      c("quantite").addEventListener("input", function () { controlerEntier(tr); });
      verrou.addEventListener("change", function () {
        prix.readOnly = !verrou.checked;
        if (verrou.checked) prix.focus(); else prix.value = initial;
      });
      tr.addEventListener("recherche:choix", function (e) {
        var a = e.detail;
        poserEntier(tr, a && !a.decimales);
        if (!a) return;
        c("libelle").value = a.libelle; c("unite").value = a.unite;
        if (c("id") && c("id").value) return;  // ligne enregistrée : son prix reste verrouillé
        initial = prix.value = a.prix_mensuel;
        etiquette.hidden = !a.prix_mensuel; verrou.checked = !a.prix_mensuel; prix.readOnly = !!a.prix_mensuel;
        c("quantite").focus();
      });
    };
    lignesContrat.querySelectorAll("tr[data-ligne-contrat]").forEach(brancherContrat);
    document.querySelector("[data-ajouter-ligne-contrat]").addEventListener("click", function () {
      ajouterLigne("ligne-contrat-vide", lignesContrat.querySelector("tbody"), brancherContrat);
    });
  }

  /* Proposition : une prestation du catalogue remplit la ligne, totaux en direct */
  var lignes = document.querySelector("[data-lignes]");
  if (lignes) {
    var catalogue = JSON.parse(document.getElementById("catalogue").textContent);
    var fr = function (n) { return n.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €"; };
    var nombre = function (v) { return parseFloat(String(v || "0").replace(",", ".")) || 0; };
    var totaux = function () {
      var ponctuel = 0, mensuel = 0;
      lignes.querySelectorAll("tr[data-ligne]").forEach(function (tr) {
        var suppr = tr.querySelector('input[name$="-DELETE"]');
        var remise = tr.querySelector('[name$="-remise"]');
        var t = nombre(tr.querySelector('[name$="-quantite"]').value) * nombre(tr.querySelector('[name$="-prix_unitaire"]').value)
          * (100 - (remise ? nombre(remise.value) : 0)) / 100;
        t = Math.round(t * 100) / 100;
        tr.querySelector("[data-total]").textContent = t ? fr(t) : "—";
        tr.style.opacity = suppr && suppr.checked ? .4 : 1;
        if (suppr && suppr.checked) return;
        if (tr.querySelector('[name$="-recurrent"]').checked) mensuel += t; else ponctuel += t;
      });
      document.querySelector("[data-total-ponctuel]").textContent = fr(ponctuel);
      document.querySelector("[data-total-mensuel]").textContent = fr(mensuel) + " / mois";
    };
    /* Article du catalogue : prix selon la quantité (tarif dégressif) et stocks, en interne seulement */
    var urlPrix = lignes.dataset.urlPrix, urlDispo = lignes.dataset.urlDispo;
    var url = function (modele, pk) { return modele.replace(/\/0\//, "/" + pk + "/"); };
    var montrerDispo = function (tr, pk) {
      var zone = tr.querySelector("[data-dispo]"), aide = tr.querySelector("[data-aide-interne]");
      if (!zone || !urlDispo || !pk) { if (zone) zone.textContent = ""; return; }
      fetch(url(urlDispo, pk), { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d) return;
          var morceaux = [];
          if (d.interne) morceaux.push(psaTexte("En stock") + " : " + d.interne.stock);
          (d.fournisseurs || []).forEach(function (f) {
            morceaux.push(f.fournisseur + " : " + (f.erreur ? "?" : (f.stock === null || f.stock === undefined ? "—" : f.stock)));
          });
          zone.textContent = morceaux.join(" · ");
          if (morceaux.length) aide.hidden = false;
        }).catch(function () {});
    };
    var appliquerArticle = function (tr, depuisArticle) {
      var sel = tr.querySelector('[name$="-article"]'); if (!sel || !sel.value || !urlPrix) return;
      var q = tr.querySelector('[name$="-quantite"]'), prix = tr.querySelector('[name$="-prix_unitaire"]');
      var lib = tr.querySelector('[name$="-libelle"]'), calc = tr.querySelector('[name$="-detail_calcul"]');
      var aide = tr.querySelector("[data-aide-interne]");
      var quantite = tr.dataset.quantiteTarif || q.value || "1";
      fetch(url(urlPrix, sel.value) + "?quantite=" + encodeURIComponent(quantite), { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (d.erreur) { tr.querySelector("[data-calcul]").textContent = d.erreur; aide.hidden = false; return; }
          if (depuisArticle || !lib.value || lib.dataset.auto === "1") { lib.value = d.libelle; lib.dataset.auto = "1"; }
          prix.value = d.prix_unitaire;
          if (d.quantite !== quantite) { tr.dataset.quantiteTarif = quantite; q.value = d.quantite; }
          else { delete tr.dataset.quantiteTarif; }
          if (depuisArticle) tr.querySelector('[name$="-recurrent"]').checked = d.recurrent;
          calc.value = d.degressif ? d.detail : "";
          tr.querySelector("[data-calcul]").textContent = d.degressif ? d.detail + " " : "";
          aide.hidden = !d.degressif && !tr.querySelector("[data-dispo]").textContent;
          totaux();
        }).catch(function () {});
    };
    var brancher = function (tr) {
      controlerEntier(tr);
      // Un seul champ de recherche : « p12 » est une prestation, « a7 » un article du catalogue.
      tr.addEventListener("recherche:choix", function (e) {
        var choix = e.detail, id = choix && !choix.libre ? String(choix.id) : "";
        var pr = tr.querySelector('[name$="-prestation"]'), ar = tr.querySelector('[name$="-article"]');
        pr.value = id.charAt(0) === "p" ? id.slice(1) : ""; ar.value = id.charAt(0) === "a" ? id.slice(1) : "";
        poserEntier(tr, choix && !choix.libre && !choix.decimales);
        if (choix && choix.libre) tr.querySelector('[name$="-libelle"]').value = choix.libelle;
        if (!id) { montrerDispo(tr, ""); tr.querySelector("[data-calcul]").textContent = ""; tr.querySelector('[name$="-detail_calcul"]').value = ""; tr.querySelector("[data-aide-interne]").hidden = true; }
        (pr.value ? pr : ar).dispatchEvent(new Event("change", { bubbles: true }));
        if (choix) tr.querySelector('[name$="-' + (choix.libre ? "prix_unitaire" : "quantite") + '"]').focus();
      });
      tr.querySelector('[name$="-quantite"]').addEventListener("input", function () { controlerEntier(tr); });
      tr.querySelector('[name$="-prestation"]').addEventListener("change", function (e) {
        var p = catalogue[e.target.value]; if (!p) return;
        var a = tr.querySelector('[name$="-article"]'); if (a) a.value = "";
        tr.querySelector('[name$="-libelle"]').value = p.libelle;
        tr.querySelector('[name$="-prix_unitaire"]').value = p.prix;
        tr.querySelector('[name$="-recurrent"]').checked = p.recurrent;
        totaux();
      });
      var art = tr.querySelector('[name$="-article"]');
      if (art) {
        art.addEventListener("change", function () {
          var pr = tr.querySelector('[name$="-prestation"]'); if (pr) pr.value = "";
          delete tr.dataset.quantiteTarif;
          appliquerArticle(tr, true); montrerDispo(tr, art.value);
        });
        tr.querySelector('[name$="-quantite"]').addEventListener("change", function () {
          delete tr.dataset.quantiteTarif;
          if (art.value) appliquerArticle(tr, false);
        });
        if (art.value) montrerDispo(tr, art.value);
      }
      tr.addEventListener("input", totaux); tr.addEventListener("change", totaux);
    };
    lignes.querySelectorAll("tr[data-ligne]").forEach(brancher);
    var ajouter = document.querySelector("[data-ajouter-ligne]");
    if (ajouter) ajouter.addEventListener("click", function () {
      ajouterLigne("ligne-vide", lignes.querySelector("tbody"), brancher);
    });
    /* Devis CESU : le trajet du client, au prix de la grille des déplacements */
    document.querySelectorAll("[data-ajouter-trajet]").forEach(function (b) {
      b.addEventListener("click", function () {
        ajouterLigne("ligne-vide", lignes.querySelector("tbody"), brancher);
        var tr = lignes.querySelector("tbody").lastElementChild, c = function (n) { return tr.querySelector('[name$="-' + n + '"]'); };
        c("libelle").value = b.dataset.libelle; c("prix_unitaire").value = b.dataset.prix; c("quantite").value = 1;
        c("deplacement").value = "True"; c("quantite").focus(); totaux();
      });
    });
    totaux();
  }
  /* Grille des déplacements : l'aller-retour suit la distance aller saisie */
  document.querySelectorAll("[data-grille-zones] [data-aller-retour]").forEach(function (sortie) {
    var champ = sortie.closest("tr").querySelector('[name$="-aller"]');
    var suivre = function () {
      var km = parseFloat(champ.value.replace(",", "."));
      sortie.textContent = km > 0 ? (km * 2).toLocaleString(document.documentElement.lang || "fr") + " km" : "—";
    };
    champ.addEventListener("input", suivre); suivre();
  });
  /* Nouveau client : recherche dans l'annuaire officiel et préremplissage */
  var annuaire = document.querySelector("[data-annuaire]");
  if (annuaire) {
    var champQ = annuaire.querySelector("input"), liste = annuaire.querySelector("[data-resultats]");
    var etat = annuaire.querySelector("[data-etat]"), minuteur = null, numero = 0, trouves = [];
    var dire = function (t) { etat.textContent = t; etat.hidden = !t; };
    var poser = function (nom, valeur) {
      var c = document.querySelector('form [name="' + nom + '"]');
      if (!c || valeur === null || valeur === undefined || valeur === "") return;
      c.value = valeur; c.dispatchEvent(new Event("change")); c.classList.remove("rempli"); void c.offsetWidth; c.classList.add("rempli");
    };
    var chercher = function () {
      var q = champQ.value.trim(), moi = ++numero;
      if (q.length < 3) { liste.hidden = true; dire(""); return; }
      dire(psaTexte("Recherche…"));
      fetch(annuaire.dataset.annuaire + "?q=" + encodeURIComponent(q), { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (moi !== numero) return;
          liste.textContent = "";
          if (d.erreur) { liste.hidden = true; dire(d.erreur); return; }
          trouves = d.resultats || [];
          if (!trouves.length) { liste.hidden = true; dire(psaTexte("Aucune entreprise trouvée. Saisie manuelle ci-dessous.")); return; }
          dire("");
          trouves.forEach(function (r, i) {
            var li = document.createElement("li"), b = document.createElement("button");
            b.type = "button"; b.dataset.i = i;
            var corps = document.createElement("span"); corps.className = "corps";
            var titre = document.createElement("span"); titre.className = "titre"; titre.textContent = r.nom;
            var meta = document.createElement("span"); meta.className = "meta";
            meta.textContent = ["SIREN " + r.siren, [r.code_postal, r.commune].filter(Boolean).join(" "), r.secteur]
              .filter(Boolean).join(" · ");
            corps.appendChild(titre); corps.appendChild(meta); b.appendChild(corps);
            var marque = !r.active ? [psaTexte("Cessée"), "alerte"] : r.deja ? [psaTexte("Déjà dans le CRM"), "attention"] : null;
            if (marque) { var p = document.createElement("span"); p.className = "pastille pastille--" + marque[1];
              p.textContent = marque[0]; b.appendChild(p); }
            li.appendChild(b); liste.appendChild(li);
          });
          liste.hidden = false;
        })
        .catch(function () { if (moi === numero) { liste.hidden = true; dire(psaTexte("L'annuaire ne répond pas. Saisie manuelle possible.")); } });
    };
    champQ.addEventListener("input", function () { clearTimeout(minuteur); minuteur = setTimeout(chercher, 350); });
    champQ.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); clearTimeout(minuteur); chercher(); } });
    liste.addEventListener("click", function (e) {
      var b = e.target.closest("button"); if (!b) return;
      var r = trouves[b.dataset.i];
      if (r.categorie) poser("categorie", r.categorie); poser("nom", r.nom); poser("siren", r.siren); poser("secteur", r.secteur);
      poser("effectif", r.effectif); poser("adresse", r.adresse); poser("code_postal", r.code_postal); poser("commune", r.commune);
      liste.hidden = true;
      dire((r.dirigeant ? psaTexte("Fiche préremplie avec %(nom)s (dirigeant : %(dirigeant)s).", { nom: r.nom, dirigeant: r.dirigeant + (r.qualite ? ", " + r.qualite : "") })
        : psaTexte("Fiche préremplie avec %(nom)s.", { nom: r.nom })) + " " + psaTexte("Vérifier puis enregistrer."));
      var nom = document.querySelector('form [name="nom"]'); if (nom) nom.focus();
    });
  }
})();

/* Case qui dépend d'un autre champ (data-si-champ, data-si-valeur) : masquée, elle n'est pas envoyée. */
(function () {
  "use strict";
  document.querySelectorAll("[data-si-champ]").forEach(function (c) {
    var source = c.form && c.form.elements[c.dataset.siChamp], zone = c.closest(".rang") || c.parentNode;
    if (!source) return;
    var regler = function () {
      var oui = source.value === c.dataset.siValeur;
      zone.hidden = !oui; c.disabled = !oui;
    };
    source.addEventListener("change", regler); regler();
  });
})();

/* Barre latérale : chacun range les modules dans l'ordre qu'il veut (souris, doigt ou clavier). */
(function () {
  "use strict";
  var nav = document.querySelector(".nav[data-menu-ordre]");
  if (!nav) return;
  var annonce = nav.querySelector("[data-menu-annonce]");
  var jeton = (document.querySelector('meta[name="csrf"]') || {}).content || "";
  var groupes = function () {
    return Array.prototype.slice.call(nav.querySelectorAll(".nav-groupe[data-module]"))
      .sort(function (a, b) { return (+a.style.order || 0) - (+b.style.order || 0); });
  };
  var nom = function (g) { return g.querySelector(".nav-titre .libelle").textContent; };
  function ranger(liste) { liste.forEach(function (g, i) { g.style.order = i + 1; }); }
  function enregistrer(liste) {
    var corps = new URLSearchParams({ ordre: JSON.stringify(liste.map(function (g) { return g.dataset.module; })) });
    fetch(nav.dataset.menuOrdre, { method: "POST", body: corps, credentials: "same-origin",
      headers: { "X-CSRFToken": jeton, "X-Requested-With": "fetch" } }).catch(function () {});
  }

  /* Clavier : flèches haut et bas sur le titre du module. */
  nav.addEventListener("keydown", function (e) {
    var t = e.target.closest && e.target.closest("[data-poignee]");
    if (!t || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
    e.preventDefault();
    var liste = groupes(), g = t.parentNode, i = liste.indexOf(g), j = e.key === "ArrowUp" ? i - 1 : i + 1;
    if (j < 0 || j >= liste.length) return;
    liste.splice(i, 1); liste.splice(j, 0, g); ranger(liste); enregistrer(liste); t.focus();
    if (annonce) annonce.textContent = nom(g) + " : position " + (j + 1) + " sur " + liste.length;
  });

  /* Glisser-déposer au pointeur (souris et écran tactile). */
  var tire = null;
  nav.addEventListener("pointerdown", function (e) {
    var t = e.target.closest && e.target.closest("[data-poignee]");
    if (!t || e.button > 0 || document.documentElement.dataset.barre === "courte") return;
    var g = t.parentNode;
    tire = { g: g, depart: e.clientY, actif: false, id: e.pointerId, liste: groupes() };
    t.setPointerCapture(e.pointerId);
  });
  nav.addEventListener("pointermove", function (e) {
    if (!tire || e.pointerId !== tire.id) return;
    var dy = e.clientY - tire.depart;
    if (!tire.actif) {
      if (Math.abs(dy) < 5) return;
      tire.actif = true; tire.g.classList.add("deplace"); nav.classList.add("en-deplacement");
    }
    // Place le module à l'endroit du pointeur, puis le fait suivre le doigt.
    var autres = tire.liste.filter(function (x) { return x !== tire.g; });
    var avant = tire.g.getBoundingClientRect().top - (parseFloat(tire.g.style.transform.replace(/[^-\d.]/g, "")) || 0);
    var rang = autres.length;
    for (var k = 0; k < autres.length; k++) {
      var r = autres[k].getBoundingClientRect();
      if (e.clientY < r.top + r.height / 2) { rang = k; break; }
    }
    autres.splice(rang, 0, tire.g); ranger(autres); tire.liste = autres;
    var apres = tire.g.getBoundingClientRect().top - (parseFloat(tire.g.style.transform.replace(/[^-\d.]/g, "")) || 0);
    tire.depart += apres - avant;
    tire.g.style.transform = "translateY(" + (e.clientY - tire.depart) + "px)";
  });
  function finir(e) {
    if (!tire || e.pointerId !== tire.id) return;
    var t = tire; tire = null;
    if (!t.actif) return;
    t.g.classList.remove("deplace"); nav.classList.remove("en-deplacement"); t.g.style.transform = "";
    enregistrer(t.liste);
    if (annonce) annonce.textContent = nom(t.g) + " : position " + (t.liste.indexOf(t.g) + 1) + " sur " + t.liste.length;
  }
  nav.addEventListener("pointerup", finir);
  nav.addEventListener("pointercancel", finir);
  // Un glisser ne doit pas ouvrir le lien qui se trouve sous le pointeur.
  nav.addEventListener("click", function (e) { if (nav.classList.contains("en-deplacement")) e.preventDefault(); }, true);
})();

/* Barre latérale : chacun replie ou déplie les groupes ; l'état est gardé sur le serveur. */
(function () {
  "use strict";
  var nav = document.querySelector(".nav[data-menu-replis]");
  if (!nav) return;
  var jeton = (document.querySelector('meta[name="csrf"]') || {}).content || "";
  var annonce = nav.querySelector("[data-menu-annonce]");
  function code(g) { return g.dataset.module; }
  function enregistrer() {
    var replis = Array.prototype.map.call(nav.querySelectorAll(".nav-groupe--replie"), code).filter(Boolean);
    fetch(nav.dataset.menuReplis, { method: "POST", credentials: "same-origin",
      body: new URLSearchParams({ replis: JSON.stringify(replis) }),
      headers: { "X-CSRFToken": jeton, "X-Requested-With": "fetch" } }).catch(function () {});
  }
  function basculer(t) {
    var g = t.parentNode, replie = g.classList.toggle("nav-groupe--replie");
    t.setAttribute("aria-expanded", replie ? "false" : "true");
    if (annonce) annonce.textContent = t.querySelector(".libelle").textContent + " " + (replie ? psaTexte("replié") : psaTexte("déplié"));
    enregistrer();
  }
  nav.addEventListener("keydown", function (e) {
    var t = e.target.closest && e.target.closest("[data-repli]");
    if (!t || (e.key !== "Enter" && e.key !== " ")) return;
    e.preventDefault(); basculer(t);
  });
  // Un clic sans glisser replie ; un glisser (5 px et plus) déplace le module.
  var depart = null;
  nav.addEventListener("pointerdown", function (e) {
    var t = e.target.closest && e.target.closest("[data-repli]");
    depart = t && e.button <= 0 ? { t: t, x: e.clientX, y: e.clientY } : null;
  });
  nav.addEventListener("pointerup", function (e) {
    if (!depart) return;
    var d = depart; depart = null;
    if (document.documentElement.dataset.barre === "courte") return;
    if (Math.abs(e.clientY - d.y) < 5 && Math.abs(e.clientX - d.x) < 5) basculer(d.t);
  });
  nav.addEventListener("pointercancel", function () { depart = null; });
})();

/* Chrono : l'affichage défile côté navigateur, le serveur garde l'heure de départ. */
(function () {
  "use strict";
  var compteurs = [];
  document.querySelectorAll("[data-chrono]").forEach(function (el) {
    var aff = el.querySelector("[data-chrono-temps]");
    if (!aff) return;
    compteurs.push({ el: el, aff: aff, id: el.dataset.chronoId || "",
                     depart: Date.now() - (parseInt(el.dataset.secondes, 10) || 0) * 1000,
                     marche: el.dataset.marche === "1", min: el.querySelector("[data-chrono-minutes]") });
  });
  function texte(s) {
    var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
    var mm = (m < 10 ? "0" : "") + m, xx = (x < 10 ? "0" : "") + x;
    return h ? h + ":" + mm + ":" + xx : mm + ":" + xx;
  }
  function tic() {
    compteurs.forEach(function (c) {
      if (!c.marche) return;
      var s = Math.floor((Date.now() - c.depart) / 1000);
      c.aff.textContent = texte(s);
      if (c.min && !c.min.dataset.touche) c.min.value = Math.max(1, Math.round(s / 60));
    });
  }
  if (compteurs.length) setInterval(tic, 1000);
  document.querySelectorAll("[data-chrono-minutes]").forEach(function (i) {
    i.addEventListener("input", function () { i.dataset.touche = "1"; });
  });

  /* Un chrono passe en marche ou en pause : panneau, pastille de l'en-tête et liste des chronos suivent. */
  function marquer(el, marche) {
    el.dataset.marche = marche ? "1" : "";
    if (el.classList.contains("chrono")) el.classList.toggle("chrono--marche", marche);
    if (el.classList.contains("chrono-pastille")) el.classList.toggle("chrono-pastille--marche", marche);
  }
  function appliquer(id, marche, secondes) {
    document.querySelectorAll("[data-chrono-id]").forEach(function (el) {
      if (el.dataset.chronoId === id) marquer(el, marche);
      else if (marche) marquer(el, false);  // un seul chrono tourne à la fois
    });
    compteurs.forEach(function (c) {
      if (c.id === id) {
        c.marche = marche;
        c.depart = Date.now() - secondes * 1000;
        c.aff.textContent = texte(secondes);
        if (c.min && !c.min.dataset.touche) c.min.value = Math.max(1, Math.round(secondes / 60));
      } else if (marche) {
        c.marche = false;
      }
    });
  }

  /* Pause et Reprendre en arrière-plan : pas de rechargement, donc rien de perdu dans la réponse
     ou la note en cours de saisie, et pas d'alerte « quitter la page ». */
  document.querySelectorAll("[data-chrono-bascule]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (!window.fetch || !window.FormData) return;
      e.preventDefault();
      var bouton = f.querySelector("button");
      if (bouton) bouton.disabled = true;
      fetch(f.action, { method: "POST", body: new FormData(f), credentials: "same-origin",
                        headers: { "X-Requested-With": "fetch", "Accept": "application/json" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (j) {
          if (j.etat === "aucun") { window.location.reload(); return; }
          appliquer(String(j.id), j.etat === "marche", j.secondes || 0);
          var cible = f.parentNode.querySelector(j.etat === "marche" ? ".chrono-si-marche button" : ".chrono-si-pause button");
          if (cible) cible.focus();
        })
        .catch(function () { f.submit(); })
        .then(function () { if (bouton) bouton.disabled = false; });
    });
  });

  /* « Ajuster » déplie la durée, le mode et la description avant d'arrêter ; « Arrêter » compte directement. */
  document.querySelectorAll("[data-chrono-arret]").forEach(function (b) {
    var f = document.getElementById(b.getAttribute("aria-controls"));
    if (!f) return;
    function ouvrir(oui) {
      f.hidden = !oui;
      b.setAttribute("aria-expanded", oui ? "true" : "false");
    }
    b.addEventListener("click", function () {
      ouvrir(f.hidden);
      if (!f.hidden) { var m = f.querySelector("[data-chrono-minutes]"); if (m) m.focus(); }
    });
    // Durée effacée puis panneau refermé : on le rouvre pour montrer ce qui bloque.
    f.addEventListener("invalid", function () { ouvrir(true); }, true);
  });

  /* Invitation flottante : « Pas maintenant » ou Échap la masque pour cette fiche jusqu'à la fin de la session. */
  document.querySelectorAll("[data-chrono-invitation]").forEach(function (inv) {
    var cle = "zapram-chrono-plus-tard:" + inv.dataset.chronoInvitation;
    function masquer() { inv.hidden = true; document.removeEventListener("keydown", echap); }
    function echap(e) { if (e.key === "Escape") { masquer(); try { sessionStorage.setItem(cle, "1"); } catch (x) {} } }
    try { if (sessionStorage.getItem(cle)) { masquer(); return; } } catch (e) {}
    document.addEventListener("keydown", echap);
    var b = inv.querySelector("[data-chrono-plus-tard]");
    if (b) b.addEventListener("click", function () {
      masquer();
      try { sessionStorage.setItem(cle, "1"); } catch (e) {}
    });
  });
  /* Onglet Contacts d'une fiche client : recherche, filtres, sélection pour l'invitation */
  document.querySelectorAll("[data-contacts]").forEach(function (bloc) {
    var lignes = Array.prototype.slice.call(bloc.querySelectorAll("[data-contact]"));
    var recherche = bloc.querySelector("[data-contacts-recherche]");
    var aucun = bloc.querySelector("[data-contacts-aucun]");
    var inviter = bloc.querySelector("[data-contacts-inviter]");
    var tout = bloc.querySelector("[data-contacts-tout]");
    var filtre = "";
    function sans(t) { return t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); }
    function correspond(l) {
      if (filtre === "cle" || filtre === "contrat" || filtre === "facturation") return (" " + (l.dataset.roles || "") + " ").indexOf(" " + filtre + " ") !== -1;
      if (filtre === "portail") return l.dataset.etat === "manager" || l.dataset.etat === "utilisateur";
      return !filtre || l.dataset.etat === filtre;
    }
    function compter() {
      if (!inviter) return;
      var n = bloc.querySelectorAll('[data-contact]:not([hidden]) input[name="contact"]:checked').length;
      inviter.disabled = !n;
      inviter.querySelector("[data-contacts-nb]").textContent = n ? " (" + n + ")" : "";
    }
    function appliquer() {
      var mots = sans(recherche ? recherche.value.trim() : "").split(/\s+/).filter(Boolean);
      var visibles = 0;
      lignes.forEach(function (l) {
        var texte = sans(l.dataset.texte || "");
        var ok = correspond(l) && mots.every(function (m) { return texte.indexOf(m) !== -1 || texte.replace(/\s/g, "").indexOf(m) !== -1; });
        l.hidden = !ok;
        if (!ok) { var c = l.querySelector('input[name="contact"]'); if (c) c.checked = false; }
        if (ok) visibles++;
      });
      if (aucun) aucun.hidden = visibles > 0;
      compter();
    }
    if (recherche) recherche.addEventListener("input", appliquer);
    bloc.querySelectorAll("[data-filtre]").forEach(function (b) {
      b.addEventListener("click", function () {
        filtre = b.dataset.filtre;
        bloc.querySelectorAll("[data-filtre]").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        appliquer();
      });
    });
    bloc.addEventListener("change", function (e) {
      if (e.target === tout) {
        bloc.querySelectorAll('[data-contact]:not([hidden]) input[name="contact"]').forEach(function (c) { c.checked = tout.checked; });
      }
      compter();
    });
  });
})();

/* Sélection par cases à cocher dans une liste (clients archivés à supprimer…) :
   « tout sélectionner » et bouton d'action actif seulement quand une case est cochée. */
(function () {
  document.querySelectorAll("[data-selection]").forEach(function (form) {
    var tout = form.querySelector("[data-selection-tout]");
    var boutons = document.querySelectorAll('[data-selection-bouton][form="' + form.id + '"]');
    function cases() { return form.querySelectorAll('tbody input[type="checkbox"]'); }
    function compter() {
      var n = form.querySelectorAll('tbody input[type="checkbox"]:checked').length;
      boutons.forEach(function (b) {
        b.disabled = !n;
        var nb = b.querySelector("[data-selection-nb]");
        if (nb) nb.textContent = n ? " (" + n + ")" : "";
      });
      if (tout) { tout.checked = n > 0 && n === cases().length; tout.indeterminate = n > 0 && n < cases().length; }
    }
    form.addEventListener("change", function (e) {
      if (e.target === tout) cases().forEach(function (c) { c.checked = tout.checked; });
      compter();
    });
    compter();
  });
})();

/* Onglet Infrastructure d'une fiche client : appareils supervisés ou non. */
(function () {
  document.querySelectorAll("[data-parc]").forEach(function (bloc) {
    var boutons = bloc.querySelectorAll("[data-parc-filtre]");
    boutons.forEach(function (b) {
      b.addEventListener("click", function () {
        boutons.forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        bloc.querySelectorAll("[data-supervise]").forEach(function (l) {
          l.hidden = !!b.dataset.parcFiltre && l.dataset.supervise !== b.dataset.parcFiltre;
        });
      });
    });
  });
})();

/* Fiche client : blocs déplaçables. « Organiser » fige le contenu des blocs ; on les glisse, ou on les
   déplace avec leurs boutons (clavier, téléphone). Chaque déplacement s'enregistre pour la personne. */
(function () {
  var onglet = document.querySelector('.fiche-onglets [aria-current="true"]');
  if (onglet) onglet.parentElement.scrollLeft = onglet.offsetLeft - 40;
  var zone = document.querySelector("[data-blocs]"), organiser = document.querySelector("[data-blocs-organiser]");
  if (!zone || !organiser) return;
  var jeton = (document.querySelector('meta[name="csrf"]') || {}).content || "";
  var barre = zone.querySelector("[data-blocs-barre]"), annonce = zone.querySelector("[data-blocs-annonce]");
  var retablir = zone.querySelector("[data-blocs-retablir]");
  var colonnes = Array.prototype.slice.call(zone.querySelectorAll("[data-colonne]"));
  var actif = false, enVol = null, avant = "", file = Promise.resolve();
  function blocs(c) { return Array.prototype.filter.call(c.children, function (b) { return b.matches("[data-bloc]"); }); }
  function etat() { return JSON.stringify(colonnes.map(function (c) { return blocs(c).map(function (b) { return b.dataset.bloc; }); })); }
  function envoyer(donnees) {
    /* Un envoi à la fois : le dernier déplacement est toujours le dernier enregistré. */
    file = file.then(function () {
      return fetch(zone.dataset.adresse, { method: "POST", credentials: "same-origin", body: new URLSearchParams(donnees),
        headers: { "X-CSRFToken": jeton, "X-Requested-With": "fetch" } });
    }).then(function (r) { if (!r.ok) throw new Error(r.status); return true; });
    var envoi = file;
    file = envoi.catch(function () {});
    return envoi;
  }
  function dire(texte, echec) {
    annonce.textContent = psaTexte(texte);
    annonce.classList.toggle("sr", !echec);
    annonce.classList.toggle("bandeau", !!echec);
    annonce.classList.toggle("bandeau--attention", !!echec);
  }
  function enregistrer() {
    if (etat() === avant) return;
    avant = etat();
    envoyer({ colonnes: avant }).then(function () { retablir.disabled = false; dire("Disposition enregistrée."); })
      .catch(function () { avant = ""; dire("Disposition non enregistrée. Vérifiez la connexion puis recommencez.", true); });
  }
  function mode(oui) {
    actif = oui;
    if (oui) avant = etat();
    zone.classList.toggle("blocs--organiser", oui);
    organiser.setAttribute("aria-pressed", oui ? "true" : "false");
    barre.hidden = !oui;
    zone.querySelectorAll("[data-bloc]").forEach(function (b) {
      b.draggable = oui;
      b.querySelector(".bloc-gestes").hidden = !oui;
      b.querySelector(".bloc-corps").inert = oui;
    });
    if (!oui) organiser.focus();
  }
  organiser.addEventListener("click", function () { mode(!actif); });
  zone.querySelector("[data-blocs-fin]").addEventListener("click", function () { mode(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && actif && !enVol) mode(false); });
  retablir.addEventListener("click", function () {
    envoyer({ retablir: "1" }).then(function () { location.reload(); })
      .catch(function () { dire("Disposition non enregistrée. Vérifiez la connexion puis recommencez.", true); });
  });
  zone.addEventListener("click", function (e) {
    var bouton = e.target.closest("[data-bloc-vers]");
    if (!bouton || !actif) return;
    var b = bouton.closest("[data-bloc]"), c = b.parentElement, vers = bouton.dataset.blocVers;
    if (vers === "haut" && b.previousElementSibling) c.insertBefore(b, b.previousElementSibling);
    if (vers === "bas" && b.nextElementSibling) c.insertBefore(b.nextElementSibling, b);
    if (vers === "colonne") colonnes[1 - colonnes.indexOf(c)].appendChild(b);
    bouton.focus();
    b.scrollIntoView({ block: "nearest" });
    enregistrer();
  });
  zone.addEventListener("dragstart", function (e) {
    var b = actif && e.target.closest && e.target.closest("[data-bloc]");
    if (!b) return;
    enVol = b;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", b.dataset.bloc);
    setTimeout(function () { b.classList.add("bloc--vol"); }, 0);
  });
  zone.addEventListener("dragover", function (e) {
    if (!enVol) return;
    e.preventDefault();
    /* La colonne sous le pointeur, même sous son dernier bloc ou quand elle est vide. */
    var c = colonnes.filter(function (x) { var r = x.getBoundingClientRect(); return e.clientX >= r.left && e.clientX <= r.right; });
    c = c.length > 1 ? (e.target.closest("[data-colonne]") || enVol.parentElement) : c[0];
    if (!c) return;
    var suivant = blocs(c).filter(function (b) {
      if (b === enVol) return false;
      var r = b.getBoundingClientRect();
      return e.clientY < r.top + Math.min(r.height / 2, 80);
    })[0] || null;
    if (enVol.parentElement !== c || enVol.nextElementSibling !== suivant) c.insertBefore(enVol, suivant);
  });
  zone.addEventListener("drop", function (e) { if (enVol) e.preventDefault(); });
  zone.addEventListener("dragend", function () {
    if (!enVol) return;
    enVol.classList.remove("bloc--vol");
    enVol = null;
    enregistrer();
  });
})();

/* Mon profil : aperçu de la photo choisie avant l'envoi. */
(function () {
  document.querySelectorAll("[data-envoi-photo]").forEach(function (form) {
    var entree = form.querySelector("input[type=file]");
    var cible = document.querySelector(".avatar--photo");
    if (!entree || !cible) return;
    entree.addEventListener("change", function () {
      var fichier = entree.files && entree.files[0];
      if (!fichier || !/^image\//.test(fichier.type)) return;
      var img = document.createElement("img");
      img.alt = "";
      img.src = URL.createObjectURL(fichier);
      cible.replaceChildren(img);
      var bouton = form.querySelector("[data-envoi-bouton]");
      if (bouton) { bouton.hidden = false; bouton.focus(); }
    });
  });
})();

/* Signatures des mails : aperçu de celle de la boîte choisie dans « De », et du code HTML collé dans les réglages.
   Le cadre est en bac à sable, sans script ; allow-same-origin sert seulement à mesurer sa hauteur. */
(function () {
  "use strict";
  function ajuster(cadre) {
    var doc = cadre.contentDocument;
    if (doc && doc.body && cadre.offsetParent) cadre.style.height = Math.min(doc.documentElement.offsetHeight + 24, 480) + "px";
  }
  function suivre(cadre) {
    cadre.addEventListener("load", function () { ajuster(cadre); });
    ajuster(cadre);
  }
  document.querySelectorAll("[data-signatures]").forEach(function (zone) {
    var champs = zone.closest("form").elements, de = champs.de, avec = champs.signature;
    function montrer() {
      zone.hidden = !avec.checked;
      zone.querySelectorAll("[data-signature]").forEach(function (s) {
        s.hidden = s.dataset.signature !== de.value;
        var cadre = s.querySelector("iframe");
        if (cadre) ajuster(cadre);
      });
    }
    zone.querySelectorAll("iframe").forEach(suivre);
    de.addEventListener("change", montrer);
    avec.addEventListener("change", montrer);
    montrer();
  });
  document.querySelectorAll("textarea[data-apercu-url]").forEach(function (source) {
    var jeton = (document.querySelector('meta[name="csrf"]') || {}).content || "";
    var titre = document.createElement("span"), cadre = document.createElement("iframe"), attente, tour = 0;
    titre.className = "zone-titre signature-apercu-titre";
    titre.textContent = cadre.title = source.dataset.apercuTitre;
    cadre.className = "signature-html";
    cadre.setAttribute("sandbox", "allow-same-origin");
    source.closest(".zone").append(titre, cadre);
    suivre(cadre);
    function rafraichir() {
      var mien = ++tour;
      titre.hidden = cadre.hidden = !source.value.trim();
      if (cadre.hidden) return;
      fetch(source.dataset.apercuUrl, { method: "POST", body: new URLSearchParams({ html: source.value }), credentials: "same-origin",
        headers: { "X-CSRFToken": jeton, "X-Requested-With": "fetch" } })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) { if (d && mien === tour) cadre.srcdoc = d.html; }).catch(function () {});
    }
    source.addEventListener("input", function () { clearTimeout(attente); attente = setTimeout(rafraichir, 400); });
    source.form.addEventListener("change", function (e) { if (e.target.name === "signature_format") ajuster(cadre); });
    rafraichir();
  });
})();

/* Éditeur de signature : mise en forme simple, écrite en HTML dans la zone de texte cachée. Tout contenu venu du
   champ ou du presse-papiers passe par le nettoyage du serveur avant d'entrer dans la page. */
(function () {
  "use strict";
  var LARGEURS = { "2": 80, "3": 140, "5": 220 };
  var jeton = (document.querySelector('meta[name="csrf"]') || {}).content || "";
  document.querySelectorAll("[data-editeur]").forEach(function (bloc) {
    var source = bloc.querySelector("textarea"), zone = bloc.querySelector(".editeur-zone"), barre = bloc.querySelector(".editeur-barre");
    var lien = bloc.querySelector(".editeur-lien"), adresse = bloc.querySelector("[data-adresse]"), boutonLien = bloc.querySelector("[data-lien]");
    var taille = bloc.querySelector("[data-taille]"), fichier = bloc.querySelector("[data-fichier]"), place = null, image = null;

    function nettoyer(html) {
      return fetch(bloc.dataset.editeur, { method: "POST", body: new URLSearchParams({ html: html }), credentials: "same-origin",
        headers: { "X-CSRFToken": jeton, "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) { return d.code; });
    }
    function retenir() {
      var s = document.getSelection();
      if (s.rangeCount && zone.contains(s.getRangeAt(0).commonAncestorContainer)) place = s.getRangeAt(0).cloneRange();
    }
    function revenir() {
      zone.focus();
      if (!place) { place = document.createRange(); place.selectNodeContents(zone); place.collapse(false); }
      var s = document.getSelection(); s.removeAllRanges(); s.addRange(place);
    }
    function ecrire() { source.value = zone.textContent.trim() || zone.querySelector("img") ? zone.innerHTML : ""; }
    function commander(nom, valeur) {
      revenir();
      document.execCommand("styleWithCSS", false, false);
      document.execCommand(nom, false, valeur);
      retenir(); ecrire(); etat();
    }
    function choisir(img) {
      if (image) image.classList.remove("choisie");
      image = img;
      if (image) image.classList.add("choisie");
    }
    function etat() {
      barre.querySelectorAll("[data-commande]").forEach(function (b) {
        if (b.dataset.commande !== "removeFormat") b.setAttribute("aria-pressed", document.queryCommandState(b.dataset.commande));
      });
    }
    function inserer(f) {
      if (!f || !/^image\/(png|jpeg|gif|webp)$/.test(f.type)) return;
      var img = new Image(), url = URL.createObjectURL(f);
      img.onload = function () {
        // Deux fois la largeur affichée au plus : net sur les écrans fins, léger dans chaque mail.
        var l = Math.min(img.naturalWidth, 440), h = Math.max(1, Math.round(img.naturalHeight * l / img.naturalWidth));
        var toile = document.createElement("canvas");
        toile.width = l; toile.height = h;
        toile.getContext("2d").drawImage(img, 0, 0, l, h);
        URL.revokeObjectURL(url);
        commander("insertHTML", '<img src="' + toile.toDataURL("image/png") + '" width="' + Math.min(l, LARGEURS["3"]) + '" alt="">');
      };
      img.src = url;
    }
    function basculerLien(ouvrir) {
      lien.hidden = !ouvrir; boutonLien.setAttribute("aria-expanded", ouvrir);
      if (ouvrir) adresse.focus();
    }
    function appliquerLien() {
      var a = adresse.value.trim();
      if (!a) return basculerLien(false);
      var texte = a;
      if (!/^(https?:|mailto:|tel:)/i.test(a)) {
        a = /^[^\s\/]+@[^\s\/]+$/.test(a) ? "mailto:" + a : /^\+?[\d\s.()-]{6,}$/.test(a) ? "tel:" + a.replace(/[^\d+]/g, "") : "https://" + a;
      }
      if (place && !place.collapsed) commander("createLink", a);
      else {
        var ancre = document.createElement("a");
        ancre.href = a; ancre.textContent = texte;
        commander("insertHTML", ancre.outerHTML);
      }
      adresse.value = ""; basculerLien(false);
    }

    source.hidden = true; zone.hidden = barre.hidden = false;
    document.execCommand("defaultParagraphSeparator", false, "div");
    if (source.value.trim()) nettoyer(source.value).then(function (code) { zone.innerHTML = code; })
      .catch(function () { zone.hidden = barre.hidden = true; source.hidden = false; });

    // Un clic dans la barre ne fait pas perdre le texte sélectionné.
    barre.addEventListener("mousedown", function (e) { if (e.target.closest("button")) e.preventDefault(); });
    barre.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.commande) commander(b.dataset.commande);
      else if ("nom" in b.dataset) commander("insertText", "{nom}");
      else if ("image" in b.dataset) fichier.click();
      else basculerLien(lien.hidden);
    });
    taille.addEventListener("change", function () {
      if (image && zone.contains(image)) { image.setAttribute("width", LARGEURS[taille.value]); image.removeAttribute("height"); image.style.width = image.style.height = ""; ecrire(); }
      else commander("fontSize", taille.value);
    });
    bloc.querySelector("[data-couleur]").addEventListener("change", function (e) { commander("foreColor", e.target.value); });
    bloc.querySelector("[data-appliquer]").addEventListener("click", appliquerLien);
    adresse.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); appliquerLien(); } else if (e.key === "Escape") { basculerLien(false); revenir(); }
    });
    fichier.addEventListener("change", function () { inserer(fichier.files[0]); fichier.value = ""; });
    zone.addEventListener("input", function () { retenir(); ecrire(); });
    zone.addEventListener("click", function (e) {
      if (e.target.closest("a")) e.preventDefault();
      choisir(e.target.tagName === "IMG" ? e.target : null);
    });
    zone.addEventListener("keydown", function () { choisir(null); });
    document.addEventListener("selectionchange", function () { if (document.activeElement === zone) { retenir(); etat(); } });
    zone.addEventListener("paste", function (e) {
      var p = e.clipboardData, html = p.getData("text/html"), texte = p.getData("text/plain");
      e.preventDefault(); retenir();
      if (!html && !texte && p.files.length) return inserer(p.files[0]);
      if (!html) return commander("insertText", texte);
      nettoyer(html).then(function (code) { commander("insertHTML", code); }).catch(function () { commander("insertText", texte); });
    });
    zone.addEventListener("drop", function (e) { e.preventDefault(); if (e.dataTransfer.files.length) inserer(e.dataTransfer.files[0]); });
    source.form.addEventListener("submit", function () { choisir(null); if (!zone.hidden && zone.innerHTML.trim()) ecrire(); });
  });
})();
