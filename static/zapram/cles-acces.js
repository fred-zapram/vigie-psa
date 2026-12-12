/* Clés d'accès (passkeys, WebAuthn) : ajout dans « Sécurité du compte » et vérification à la connexion.
   Les options viennent du serveur (py_webauthn, en base64url) ; la réponse lui est renvoyée en JSON. */
(function () {
  "use strict";
  function versOctets(s) {
    s = s.replace(/-/g, "+").replace(/_/g, "/");
    while (s.length % 4) s += "=";
    var b = atob(s), t = new Uint8Array(b.length);
    for (var i = 0; i < b.length; i++) t[i] = b.charCodeAt(i);
    return t.buffer;
  }
  function versTexte(tampon) {
    var o = new Uint8Array(tampon), s = "";
    for (var i = 0; i < o.length; i++) s += String.fromCharCode(o[i]);
    return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }
  function descripteurs(liste) {
    return (liste || []).map(function (d) { return Object.assign({}, d, { id: versOctets(d.id) }); });
  }
  function envoyer(url, csrf, corps) {
    return fetch(url, { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify(corps) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); });
  }
  function lireOptions(url) {
    return fetch(url, { credentials: "same-origin" }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.erreur || ""); return j; });
    });
  }
  function brancher(bloc, action) {
    var bouton = bloc.querySelector("[data-cles-bouton]");
    var message = bloc.querySelector("[data-cles-message]");
    if (!window.PublicKeyCredential || !navigator.credentials) {
      var nonGere = bloc.querySelector(".cles-non-gere");
      if (nonGere) nonGere.hidden = false;
      if (bouton) bouton.disabled = true;
      return;
    }
    bouton.addEventListener("click", function () {
      bouton.disabled = true;
      message.textContent = bloc.dataset.txtAttente;
      action(bloc).then(function (res) {
        if (res.ok && res.j.suivant) { window.location.assign(res.j.suivant); return; }
        message.textContent = res.j.erreur || bloc.dataset.txtErreur;
        if (res.j.suivant) window.location.assign(res.j.suivant);
        bouton.disabled = false;
      }).catch(function (e) {
        message.textContent = (e && e.name === "NotAllowedError") ? bloc.dataset.txtAnnule : ((e && e.message) || bloc.dataset.txtErreur);
        bouton.disabled = false;
      });
    });
  }
  // Ajout d'une clé
  document.querySelectorAll("[data-cles-ajout]").forEach(function (bloc) {
    brancher(bloc, function (b) {
      return lireOptions(b.dataset.options).then(function (o) {
        o.challenge = versOctets(o.challenge);
        o.user.id = versOctets(o.user.id);
        o.excludeCredentials = descripteurs(o.excludeCredentials);
        return navigator.credentials.create({ publicKey: o });
      }).then(function (c) {
        var r = c.response;
        return envoyer(b.dataset.envoi, b.dataset.csrf, {
          nom: (b.querySelector("[data-cles-nom]") || {}).value || "",
          reponse: { id: c.id, rawId: versTexte(c.rawId), type: c.type,
            authenticatorAttachment: c.authenticatorAttachment || undefined,
            clientExtensionResults: c.getClientExtensionResults ? c.getClientExtensionResults() : {},
            response: { clientDataJSON: versTexte(r.clientDataJSON), attestationObject: versTexte(r.attestationObject),
              transports: r.getTransports ? r.getTransports() : [] } } });
      });
    });
  });
  // Vérification à la connexion
  document.querySelectorAll("[data-cles-connexion]").forEach(function (bloc) {
    brancher(bloc, function (b) {
      return lireOptions(b.dataset.options).then(function (o) {
        o.challenge = versOctets(o.challenge);
        o.allowCredentials = descripteurs(o.allowCredentials);
        return navigator.credentials.get({ publicKey: o });
      }).then(function (c) {
        var r = c.response;
        return envoyer(b.dataset.envoi, b.dataset.csrf, { id: c.id, rawId: versTexte(c.rawId), type: c.type,
          authenticatorAttachment: c.authenticatorAttachment || undefined,
          clientExtensionResults: c.getClientExtensionResults ? c.getClientExtensionResults() : {},
          response: { clientDataJSON: versTexte(r.clientDataJSON), authenticatorData: versTexte(r.authenticatorData),
            signature: versTexte(r.signature), userHandle: r.userHandle ? versTexte(r.userHandle) : null } });
      });
    });
  });
})();
