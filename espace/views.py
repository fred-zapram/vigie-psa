"""Écrans du socle : connexion, tableau de bord, clients, contacts, contrats, déplacements."""
import json
import unicodedata
from collections import OrderedDict
from datetime import timedelta
from decimal import Decimal
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Max, ProtectedError, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from catalogue.models import Article
from clients.models import (Client, Contact, Contrat, LogoClient, Note, Site, TrancheDeplacement, prix_deplacement,
                            tranche_deplacement)
from commercial.models import Activite, Etape, Opportunite, Piste, Proposition
from comptes.models import Profil

import fichiers
from clients import annuaire
from config.securite import adresse_interne
from facturation.models import SuspensionContrat
from installation.options import option_active
from integrations.panneaux import panneaux_client

from . import disposition
from .disposition import bloc
from .forms import (ActiviteRapideForm, CalculDeplacementForm, ClientCreationForm, ClientForm,
                    ContactForm, ContratForm, HorsZoneForm, NoteForm, NotePriveeForm, SiteForm, ZonesFormSet)
from django.utils.formats import date_format
from django.utils.translation import gettext as _, ngettext, pgettext



def ecran(vue):
    """Réservé aux membres de l'équipe (comptes Authentik du groupe CRM ou secours)."""
    @wraps(vue)
    def enveloppe(request, *args, **kwargs):
        return vue(request, *args, **kwargs)
    return user_passes_test(lambda u: u.is_active and u.is_staff)(enveloppe)


def suivant(request, defaut):
    """Adresse de retour sûre (?suivant=/…), sinon la valeur par défaut."""
    return adresse_interne(request, request.POST.get("suivant") or request.GET.get("suivant"), defaut)


# --- Connexion ---------------------------------------------------------------

@require_POST
def deconnexion(request):
    logout(request)
    return redirect(settings.LOGIN_URL)


# --- Tableau de bord ---------------------------------------------------------

def _mois_suivants(n=6):
    aujourdhui = timezone.localdate().replace(day=1)
    mois, a = [], aujourdhui
    for _i in range(n):
        mois.append(a)
        a = (a + timedelta(days=32)).replace(day=1)
    return mois


@ecran
def tableau_de_bord(request):
    aujourdhui = timezone.localdate()
    contexte = {"aujourdhui": aujourdhui}
    if request.user.is_superuser and settings.PSA_ASSISTANT:
        from installation.models import Installation
        installation = Installation.courante()
        if installation is None:  # premier lancement : l'assistant d'installation
            return redirect("installation_etape", "societe")
        contexte["installation_a_reprendre"] = installation.termine_le is None
    if "relation_client" in request.modules:
        contexte.update({
            "nb_clients": Client.objects.filter(statut=Client.Statut.CLIENT).count(),
            "nb_prospects": Client.objects.filter(statut=Client.Statut.PROSPECT).count(),
            "notes": Note.objects.select_related("client")[:6],
            "contrats_fin": Contrat.objects.filter(
                fin__gte=aujourdhui, fin__lte=aujourdhui + timedelta(days=60)).select_related("client")[:5],
        })
    if "commercial" in request.modules:
        contexte.update(_tableau_commercial(aujourdhui))
    return render(request, "espace/tableau_de_bord.html", contexte)


def _tableau_commercial(aujourdhui):
    """Partie « Commercial » du tableau de bord (module réservé, voir droits.modules)."""
    ouvertes = list(Opportunite.objects.ouvertes()
                    .select_related("client", "etape").prefetch_related("activites"))
    relances = (Activite.objects.filter(fait=False, echeance__lte=aujourdhui)
                .select_related("client", "opportunite", "piste").order_by("echeance"))
    a_venir = (Activite.objects.filter(fait=False, echeance__gt=aujourdhui,
                                       echeance__lte=aujourdhui + timedelta(days=7))
               .select_related("client", "opportunite").order_by("echeance")[:5])

    # Prévision : valeur pondérée par mois de clôture prévue (sans date : mois en cours).
    prevision = OrderedDict((m, Decimal(0)) for m in _mois_suivants())
    for o in ouvertes:
        d = (o.cloture_prevue or aujourdhui).replace(day=1)
        d = max(d, aujourdhui.replace(day=1))
        if d in prevision:
            prevision[d] += o.valeur_ponderee
    pic = max(prevision.values(), default=0) or 1
    prevision = [{"mois": date_format(m, pgettext("format de date : mois abrégé", "N")), "annee": m.year, "valeur": v,
                  "hauteur": int(v / pic * 100)} for m, v in prevision.items()]

    # Pipeline par étape.
    etapes = []
    for e in Etape.objects.filter(nature=Etape.Nature.EN_COURS):
        lot = [o for o in ouvertes if o.etape_id == e.pk]
        etapes.append({"etape": e, "nombre": len(lot), "valeur": sum((o.valeur for o in lot), Decimal(0))})
    pic_e = max((e["valeur"] for e in etapes), default=0) or 1
    for e in etapes:
        e["largeur"] = int(e["valeur"] / pic_e * 100)

    # Transformation par source : pistes reçues → affaires gagnées.
    sources = []
    gagnees = Opportunite.objects.filter(etape__nature=Etape.Nature.GAGNEE, piste__isnull=False)
    for code, nom in Client.Source.choices:
        recues = Piste.objects.filter(source=code).count()
        if recues:
            g = gagnees.filter(piste__source=code).count()
            sources.append({"nom": nom, "recues": recues, "gagnees": g, "taux": round(100 * g / recues)})

    debut_mois = aujourdhui.replace(day=1)
    return {
        "relances": relances,
        "a_venir": a_venir,
        "ouvertes_nb": len(ouvertes),
        "pipeline_total": sum((o.valeur for o in ouvertes), Decimal(0)),
        "pipeline_pondere": sum((o.valeur_ponderee for o in ouvertes), Decimal(0)),
        "gagne_mois": sum((o.valeur for o in Opportunite.objects.filter(
            etape__nature=Etape.Nature.GAGNEE, close_le__gte=debut_mois)), Decimal(0)),
        "endormies": [o for o in ouvertes if o.est_endormie][:5],
        "prevision": prevision,
        "etapes": etapes,
        "sources": sources,
        "pistes": Piste.objects.filter(statut=Piste.Statut.NOUVELLE)[:5],
    }


# --- Clients ----------------------------------------------------------------

def _tri_clients(request):
    """Tri de la liste des clients : celui demandé (?tri=), retenu pour la personne, sinon son dernier choix."""
    demande = request.GET.get("tri")
    retenu = (Profil.objects.filter(utilisateur=request.user).values_list("tri_clients", flat=True).first()
              or Profil.TriClients.NOM)
    if demande not in Profil.TriClients.values or demande == retenu:
        return retenu
    Profil.objects.update_or_create(utilisateur=request.user, defaults={"tri_clients": demande})
    return demande


def _cle_alphabetique(nom):
    """« Électricité » se range à E et « iConseil » à I, quelle que soit la base (l'image PostgreSQL
    Alpine classe les minuscules et les accents après Z)."""
    return "".join(c for c in unicodedata.normalize("NFKD", nom.casefold()) if not unicodedata.combining(c))


@ecran
def clients_liste(request):
    q = request.GET.get("q", "").strip()
    statut = request.GET.get("statut", "")
    type_ = request.GET.get("type", "")
    base = Client.objects.all()
    if type_ == "cesu":
        base = base.filter(cesu=True)
    elif type_ in Client.Type.values:
        base = base.filter(type=type_)
    elif type_ in Client.Categorie.values:
        base = base.filter(categorie=type_)
    if q:
        base = base.filter(Q(nom__icontains=q) | Q(code__icontains=q) | Q(code_client__icontains=q)
                           | Q(email__icontains=q)
                           | Q(telephone__icontains=q) | Q(sites__commune__icontains=q)
                           | Q(contacts__nom__icontains=q) | Q(secteur__icontains=q)).distinct()
    compteurs = dict(base.values_list("statut").annotate(n=Count("id", distinct=True)))
    archives = Client.Statut.ARCHIVE
    # « Tous les clients » laisse de côté les archivés : ils ont leur onglet.
    onglets = ([("", _("Tous les clients"), sum(n for k, n in compteurs.items() if k != archives))]
               + [(k, v, compteurs.get(k, 0)) for k, v in Client.Statut.choices if k != archives]
               + [(archives, _("Archivés"), compteurs.get(archives, 0))])
    liste = base.filter(statut=statut) if statut else base.exclude(statut=archives)
    modifier = statut == archives and request.GET.get("modifier") == "1"
    tri = _tri_clients(request)
    if tri == Profil.TriClients.CODE:
        ordre = list(liste.order_by("code_client", "pk").values_list("pk", flat=True))
    else:
        ordre = [pk for pk, _nom in sorted(liste.order_by().values_list("pk", "nom"),
                                           key=lambda c: (_cle_alphabetique(c[1]), c[0]))]
    page = Paginator(ordre, 50).get_page(request.GET.get("page"))
    fiches = (Client.objects.annotate(
                affaires=Count("opportunites", filter=Q(opportunites__etape__nature="en_cours"), distinct=True),
                dernier=Max("historique__date"))
              .select_related("logo").defer("logo__contenu", "logo__original")
              .prefetch_related("sites", "contacts").in_bulk(list(page.object_list)))
    page.object_list = [fiches[pk] for pk in page.object_list if pk in fiches]
    return render(request, "espace/clients/liste.html", {
        "tri": tri, "tris": Profil.TriClients.choices,
        "page": page, "q": q, "statut": statut, "type": type_, "onglets": onglets,
        "archives": statut == archives, "modifier": modifier, "modifier_param": "&modifier=1" if modifier else "",
        "types": [(k, v) for k, v in Client.Categorie.choices]})


@ecran
@require_POST
def clients_supprimer(request):
    """Suppression définitive des clients archivés cochés dans la liste (mode Modifier).

    Seuls les archivés peuvent partir, et jamais avec leurs pièces : un client
    qui a des devis, contrats, factures, bons, tickets ou projets est gardé, avec la raison.
    """
    retour = suivant(request, "/clients/?statut=archive&modifier=1")
    choisis = Client.objects.filter(pk__in=[pk for pk in request.POST.getlist("client") if pk.isdigit()],
                                    statut=Client.Statut.ARCHIVE)
    supprimes, gardes = [], []
    for client in choisis:
        nom = str(client)
        pieces = client.pieces_liees()
        if pieces:
            gardes.append(_("%(client)s (%(pieces)s)") % {"client": nom, "pieces": ", ".join(pieces)})
            continue
        try:
            client.supprimer_definitivement()
        except ProtectedError:
            gardes.append(_("%(client)s (encore cité ailleurs)") % {"client": nom})
        else:
            supprimes.append(nom)
    if supprimes:
        messages.success(request, ngettext("%(n)s client supprimé définitivement : %(noms)s.",
                                           "%(n)s clients supprimés définitivement : %(noms)s.",
                                           len(supprimes)) % {"n": len(supprimes), "noms": ", ".join(supprimes)})
    if gardes:
        messages.warning(request, ngettext(
            "Gardé pour ne pas toucher à ses pièces : %(liste)s.",
            "Gardés pour ne pas toucher à leurs pièces : %(liste)s.", len(gardes)) % {"liste": " ; ".join(gardes)})
    if not supprimes and not gardes:
        messages.info(request, _("Aucun client archivé sélectionné."))
    return redirect(retour)


def _frise(client, commercial=True):
    """Tout ce qui s'est passé avec le client, du plus récent au plus ancien.

    Sans le module Commercial : seulement les échanges notés et les contrats.
    """
    evenements = []
    for n in client.historique.select_related("auteur"):
        evenements.append({"date": n.date, "genre": n.type, "libelle": n.get_type_display(),
                           "texte": n.texte, "auteur": n.auteur})
    for c in client.contrats.all():
        evenements.append({"date": c.debut, "genre": "contrat", "libelle": _("Contrat"),
                           "texte": c.intitule or c.get_type_display()})
    if commercial:
        evenements += _frise_commerciale(client)
    evenements.sort(key=lambda e: e["date"], reverse=True)
    return evenements[:60]


def _frise_commerciale(client):
    evenements = []
    for a in client.activites.filter(fait=True).select_related("opportunite"):
        evenements.append({"date": timezone.localdate(a.fait_le) if a.fait_le else a.echeance,
                           "genre": a.type, "libelle": f"{a.get_type_display()} fait",
                           "texte": a.objet + (f" : {a.resultat}" if a.resultat else ""),
                           "lien": a.opportunite})
    for o in client.opportunites.select_related("etape"):
        evenements.append({"date": timezone.localdate(o.cree_le), "genre": "affaire",
                           "libelle": _("Affaire ouverte"), "texte": o.intitule, "lien": o})
        if o.close_le:
            evenements.append({"date": o.close_le, "genre": o.etape.nature,
                               "libelle": _("Affaire %(lower)s") % {"lower": o.etape.nom.lower()}, "texte": o.intitule, "lien": o})
    for p in Proposition.objects.filter(opportunite__client=client).select_related("opportunite"):
        if p.envoyee_le:
            evenements.append({"date": p.envoyee_le, "genre": "proposition",
                               "libelle": _("Devis %(numero)s envoyé") % {"numero": p.numero},
                               "texte": p.objet or p.opportunite.intitule, "lien": p})
    return evenements


BLOCS = "espace/clients/"  # gabarits des blocs


def _blocs_integrations(client, request, volet):
    """Un bloc par connecteur, déplaçable comme les autres."""
    blocs = []
    for p in panneaux_client(client, request, volet):
        html = render_to_string(BLOCS + "_panneau_erreur.html", {"p": p}) if p.get("erreur") else p["html"]
        if html.strip():
            blocs.append(bloc(f"integration-{p['connecteur'].code}", 0, html=html))
    return blocs


@ecran
@require_POST
def client_disposition(request, onglet):
    """Enregistre (ou rétablit) la place des blocs d'un onglet, pour la personne connectée seulement."""
    if onglet not in ("ensemble", "commercial", "infrastructure"):
        raise Http404
    if request.POST.get("retablir"):
        disposition.retablir(request.user, onglet)
        return JsonResponse({"ok": True})
    try:
        colonnes = disposition.valider(json.loads(request.POST.get("colonnes", "")))
    except ValueError:
        colonnes = None
    if colonnes is None:
        return JsonResponse({"erreur": _("Disposition illisible.")}, status=400)
    disposition.enregistrer(request.user, onglet, colonnes)
    return JsonResponse({"ok": True})


def _contexte_commercial(client, request):
    """Contrats, affaires, relances et sites d'un client."""
    aujourdhui = timezone.localdate()
    sites = list(client.sites.all())
    for s in sites:
        s.prix = s.prix_deplacement()
    return {
        "client": client, "sites": sites, "contrats": client.contrats.all(),
        "affaires": client.opportunites.select_related("etape").order_by("etape__ordre"),
        "actions": client.activites.filter(fait=False).select_related("opportunite"),
        "action_form": ActiviteRapideForm(), "aujourdhui": aujourdhui,
    }


@ecran
def client_fiche(request, pk):
    client = get_object_or_404(Client.objects.select_related("responsable"), pk=pk)
    blocs = [bloc("support", 0, BLOCS + "_support.html")] if "support" in request.modules else []
    blocs += [bloc("historique", 0, BLOCS + "_historique.html"), bloc("contacts", 1, BLOCS + "_contacts_cles.html"),
              bloc("note", 1, BLOCS + "_note_privee.html")]
    if not frozenset(("commercial", "projet")).isdisjoint(request.modules):
        blocs.append(bloc("documents", 1, BLOCS + "_documents_projet.html"))
    return render(request, "espace/clients/fiche.html", {
        "documents": client.documents_projet.select_related("devis", "projet").prefetch_related("exports"),
        **disposition.ranger(request.user, "ensemble", blocs),
        "client": client,
        "a_surveiller": _a_surveiller(client, request),
        "contacts": client.contacts.all(),
        "frise": _frise(client, commercial="commercial" in request.modules),
        "note_form": NoteForm(),
        "note_privee_form": NotePriveeForm(instance=client),
        "contacts_cles": _contacts_cles(client),
    })


def _hors_contrat(client):
    """Nombre d'appareils hors contrat ; 0 si le client n'a pas de contrat d'infogérance."""
    from parc.services import non_couverts
    from parc.templatetags.parc import a_un_contrat_msp
    return len(non_couverts(client)) if a_un_contrat_msp(client) else 0


def _a_surveiller(client, request):
    """Ce qui demande une action chez ce client, du plus pressant au moins pressant."""
    aujourdhui, points = timezone.localdate(), []
    def point(ton, icone, titre, detail, lien):
        points.append({"ton": ton, "icone": icone, "titre": titre, "detail": detail, "lien": lien})
    commercial, infra = f"/clients/{client.pk}/commercial/", f"/clients/{client.pk}/infrastructure/"
    if "commercial" in request.modules:
        for a in client.activites.filter(fait=False, echeance__lt=aujourdhui):
            point("alerte", "relances", _("Relance en retard"), a.objet, commercial)
        for c in client.contrats.filter(fin__gte=aujourdhui, fin__lte=aujourdhui + timedelta(days=60)):
            point("attention", "contrat", _("Contrat à renouveler"),
                  _("%(c)s, fin le %(d)s") % {"c": c.intitule or c.get_type_display(),
                                              "d": date_format(c.fin, "SHORT_DATE_FORMAT")}, commercial)
    if n := _hors_contrat(client):
        point("attention", "ordinateur", ngettext("%(n)s appareil hors contrat", "%(n)s appareils hors contrat", n) % {"n": n},
              _("Aucun contrat d'infogérance ne les couvre"), infra)
    silencieux = [a for a in client.parc_actif if a.silencieux]
    if silencieux:
        n = len(silencieux)
        point("attention", "ordinateur", ngettext("%(n)s appareil silencieux", "%(n)s appareils silencieux", n) % {"n": n},
              ", ".join(str(a) for a in silencieux[:3]), infra)
    doc = getattr(client, "documentation", None) if "documentation" in request.modules else None
    if doc and (n := doc.avancement()["a_completer"]):
        point("info", "documentation", _("Documentation à compléter"),
              ngettext("%(n)s section avec des informations manquantes", "%(n)s sections avec des informations manquantes", n) % {"n": n}, infra)
    return points


@ecran
def client_commercial(request, pk):
    client = get_object_or_404(Client.objects.select_related("responsable"), pk=pk)
    blocs = [bloc("contrats", 0, BLOCS + "_contrats.html")]
    if "commercial" in request.modules:
        blocs += [bloc("affaires", 0, BLOCS + "_affaires.html"), bloc("relances", 0, BLOCS + "_relances.html")]
    blocs += _blocs_integrations(client, request, "commercial")
    blocs += [bloc("fiche", 1, BLOCS + "_fiche.html"), bloc("sites", 1, BLOCS + "_sites.html")]
    return render(request, "espace/clients/commercial.html", {
        **_contexte_commercial(client, request), **disposition.ranger(request.user, "commercial", blocs)})


@ecran
def client_infrastructure(request, pk):
    """Onglet technique : parc, outils de gestion reliés, documentation et secrets."""
    client = get_object_or_404(Client, pk=pk)
    appareils = list(client.parc_actif.select_related("contact", "contrat").prefetch_related("sources"))
    rang = {t: i for i, t in enumerate(("serveur", "reseau", "ordinateur", "mobile", "tablette", "imprimante", "autre"))}
    appareils.sort(key=lambda a: (rang.get(a.type, 9), str(a).lower()))
    supervises = sum(a.supervise for a in appareils)
    contexte = {"client": client, "appareils": appareils, "nb_supervises": supervises,
                "non_couverts": _hors_contrat(client),
                "sans_contact": sum(1 for a in appareils if not a.contact_id and (a.utilisateur or a.utilisateur_email)),
                "nb_non_supervises": len(appareils) - supervises,
                "fichiers_distants": fichiers.distant(), "fichiers_nom": fichiers.nom_serveur()}
    blocs = [bloc("parc", 0, BLOCS + "_infra_parc.html"), *_blocs_integrations(client, request, "infrastructure")]
    doc = getattr(client, "documentation", None) if "documentation" in request.modules else None
    if "documentation" in request.modules:
        blocs.append(bloc("documentation", 1, BLOCS + "_infra_documentation.html"))
    if doc:
        blocs.append(bloc("secrets", 1, BLOCS + "_infra_secrets.html"))
        contexte.update(doc=doc, avancement=doc.avancement(), nb_secrets=len(doc.references()),
                        a_completer=doc.a_completer()[0])
    blocs.append(bloc("dossier", 1, BLOCS + "_dossier.html"))
    contexte.update(disposition.ranger(request.user, "infrastructure", blocs))
    return render(request, "espace/clients/infrastructure.html", contexte)


# Rôles d'un contact chez un client : étoile de la vue d'ensemble, contrat, facturation.
ROLES_CONTACT = {"cle": "contacts_cles", "contrat": "contacts_contrat", "facturation": "contacts_facturation"}


def _roles(client):
    """{pk du contact: {"cle", "contrat", "facturation"…}}"""
    roles = {}
    for role, champ in ROLES_CONTACT.items():
        for pk in getattr(client, champ).values_list("pk", flat=True):
            roles.setdefault(pk, set()).add(role)
    return roles


def _contacts_cles(client):
    """Contacts de la vue d'ensemble : seulement ceux désignés à la main (étoile, contrat ou
    facturation dans l'onglet Contacts). Aucun choix automatique : sans désignation, le panneau
    invite à en faire une."""
    roles = _roles(client)
    contacts = list(client.contacts.filter(pk__in=roles)
                    .prefetch_related("acces_portail").select_related("invitation_portail"))
    for p in contacts:
        p.roles = roles[p.pk]
    return {"contacts": contacts}


def _etat_portail(contact):
    """manager, utilisateur, coupe, invite ou aucun : sert aux filtres de l'onglet Contacts."""
    acces = next(iter(contact.acces_portail.all()), None)
    if acces:
        if not acces.actif:
            return "coupe"
        return "manager" if acces.manager else "utilisateur"
    return "invite" if getattr(contact, "invitation_portail", None) else "aucun"


@ecran
def client_contacts(request, pk):
    """Onglet Contacts de la fiche : tous les contacts, recherche, filtres, invitation groupée."""
    client = get_object_or_404(Client, pk=pk)
    roles = _roles(client)
    contacts = list(client.contacts.select_related("invitation_portail").prefetch_related("acces_portail"))
    for p in contacts:
        p.roles = roles.get(p.pk, set())
        p.est_cle = "cle" in p.roles
        p.etat_portail = _etat_portail(p)
    compte = {e: sum(1 for p in contacts if p.etat_portail == e)
              for e in ("manager", "utilisateur", "coupe", "invite", "aucun")}
    return render(request, "espace/clients/contacts.html", {
        "client": client, "contacts": contacts, "nb_contacts": len(contacts),
        "nb_roles": {r: sum(1 for p in contacts if r in p.roles) for r in ROLES_CONTACT},
        "roles_relation": [("contrat", _("Contrat")), ("facturation", _("Facturation"))],
        "compte": compte, "sur_portail": compte["manager"] + compte["utilisateur"],
        "portail_actif": "support" in request.modules and _portail_configure(),
    })


def _portail_configure():
    from support import authentik
    return authentik.configure()


@ecran
@require_POST
def client_contact_role(request, pk, contact_pk, role):
    """Ajoute ou retire un rôle (contact clé, contrat, facturation) à un contact du client."""
    if role not in ROLES_CONTACT:
        raise Http404
    client = get_object_or_404(Client, pk=pk)
    contact = get_object_or_404(client.contacts, pk=contact_pk)
    liste = getattr(client, ROLES_CONTACT[role])
    if liste.filter(pk=contact.pk).exists():
        liste.remove(contact)
    else:
        liste.add(contact)
    return redirect(suivant(request, f"/clients/{client.pk}/contacts/"))


@ecran
@require_POST
def client_contacts_inviter(request, pk):
    """Invite au portail les contacts cochés dans l'onglet Contacts (rôle utilisateur)."""
    client = get_object_or_404(Client, pk=pk)
    retour = f"/clients/{client.pk}/contacts/"
    if "support" not in request.modules or not _portail_configure():
        messages.error(request, _("Le portail support n'est pas ouvert pour votre compte."))
        return redirect(retour)
    from support.views import inviter_au_portail
    choisis = (client.contacts.filter(pk__in=request.POST.getlist("contact"))
               .exclude(acces_portail__isnull=False).exclude(email=""))
    envoyes, erreurs = 0, []
    for contact in choisis:
        erreur = inviter_au_portail(contact, False, request.user)
        if erreur:
            erreurs.append(f"{contact} : {erreur}")
        else:
            envoyes += 1
    if envoyes:
        messages.success(request, ngettext("%(n)s invitation au portail envoyée.", "%(n)s invitations au portail envoyées.",
                                           envoyes) % {"n": envoyes})
    for e in erreurs:
        messages.error(request, e)
    if not envoyes and not erreurs:
        messages.info(request, _("Aucun contact à inviter dans la sélection (déjà sur le portail ou sans adresse mail)."))
    return redirect(retour)


def _signaler_cesu(request, client):
    """Case CESU changée sur un client existant : ce qui s'arrête, et ce qui reste à faire à la main."""
    if not client.cesu:
        messages.info(request, _("Ce client redevient facturable. Le temps saisi pendant la période CESU ne se facturera "
                                 "pas. Ses mensualités et contrats restent arrêtés : vérifier leur date de début avant "
                                 "de les relancer."))
        return
    from facturation.models import Facture
    bloquees = [f for f in client.factures_psa.select_related("client").filter(
        statut__in=(Facture.Statut.A_EMETTRE, Facture.Statut.ERREUR, Facture.Statut.BROUILLON)) if f.bloquee_cesu]
    if bloquees:
        messages.warning(request, ngettext(
            "%(n)s facture préparée ne partira plus, à abandonner : %(liste)s.",
            "%(n)s factures préparées ne partiront plus, à abandonner : %(liste)s.", len(bloquees)) % {
                "n": len(bloquees), "liste": ", ".join(f.reference for f in bloquees)})


@ecran
def client_formulaire(request, pk=None):
    client = get_object_or_404(Client, pk=pk) if pk else None
    Formulaire = ClientForm if client else ClientCreationForm
    form = Formulaire(request.POST or None, request.FILES or None, instance=client,
                      initial=None if client else {"responsable": request.user})
    if request.method == "POST" and form.is_valid():
        c = form.save()
        if "cesu" in form.changed_data and client:
            _signaler_cesu(request, c)
        if not client and (form.cleaned_data["commune"] or form.cleaned_data["adresse"]):
            Site.objects.create(client=c, nom="Siège" if c.siren else "Principal",
                                adresse=form.cleaned_data["adresse"],
                                code_postal=form.cleaned_data["code_postal"],
                                commune=form.cleaned_data["commune"])
        messages.success(request, _("Fiche enregistrée."))
        return redirect("client", pk=c.pk)
    return render(request, "espace/clients/formulaire.html" if not client else "espace/formulaire.html", {
        "form": form, "titre": _("Modifier %(client)s") % {"client": client} if client else _("Nouveau client"),
        "retour": f"/clients/{client.pk}/" if client else "/clients/",
        "fil": [(_("Clients"), "/clients/")] + ([(client.nom, f"/clients/{client.pk}/")] if client else [])})


@ecran
def client_logo(request, pk):
    from support.images_article import reponse
    return reponse(get_object_or_404(LogoClient.objects.only("contenu", "type_mime"), client_id=pk))


@ecran
def client_annuaire(request):
    """Recherche dans l'annuaire officiel, pour préremplir un nouveau client."""
    try:
        resultats = annuaire.rechercher(request.GET.get("q", ""))
    except annuaire.AnnuaireIndisponible:
        return JsonResponse({"erreur": _("L'annuaire des entreprises ne répond pas. Saisie manuelle possible.")},
                            status=502)
    connus = set(Client.objects.filter(siren__in=[r["siren"] for r in resultats])
                 .values_list("siren", flat=True))
    for r in resultats:
        r["deja"] = r["siren"] in connus
    return JsonResponse({"resultats": resultats})


@ecran
@require_POST
def client_actualiser(request, pk):
    """Met la fiche à jour depuis l'annuaire officiel (à partir du SIREN)."""
    client = get_object_or_404(Client, pk=pk)
    if not client.siren:
        messages.error(request, _("Renseigner d'abord le SIREN pour mettre la fiche à jour."))
        return redirect("client", pk=pk)
    try:
        r = annuaire.par_siren(client.siren)
    except annuaire.AnnuaireIndisponible:
        messages.error(request, _("L'annuaire des entreprises ne répond pas. Réessayer plus tard."))
        return redirect("client", pk=pk)
    if r is None:
        messages.error(request, _("SIREN %(siren)s introuvable dans l'annuaire des entreprises.") % {"siren": client.siren})
        return redirect("client", pk=pk)
    changements = []
    if r["secteur"] and r["secteur"] != client.secteur:
        client.secteur = r["secteur"]
        changements.append("secteur")
    if r["effectif"] is not None and r["effectif"] != client.effectif:
        client.effectif = r["effectif"]
        changements.append("effectif")
    if r.get("categorie") and not client.categorie:
        client.categorie = r["categorie"]
        changements.append(_("type de client"))
    if changements:
        client.save()
    if r["commune"] and not client.sites.exists():
        Site.objects.create(client=client, nom="Siège", adresse=r["adresse"],
                            code_postal=r["code_postal"], commune=r["commune"])
        changements.append(_("adresse du siège"))
    siege = client.sites.filter(nom="Siège").first()
    ecarts = []
    if r["nom"] and r["nom"].casefold() != client.nom.casefold():
        ecarts.append(_("raison sociale officielle « %(valeur)s »") % {"valeur": r['nom']})
    if siege and r["commune"] and (siege.code_postal, siege.adresse.casefold()) != (
            r["code_postal"], r["adresse"].casefold()):
        ecarts.append(_("siège officiel : %(valeur)s, %(valeur2)s %(valeur3)s") % {"valeur": r['adresse'], "valeur2": r['code_postal'], "valeur3": r['commune']})
    if not r["active"]:
        messages.error(request, _("Attention : cette entreprise est déclarée cessée dans l'annuaire officiel."))
    texte = (_("Fiche mise à jour : ") + ", ".join(changements) + "." if changements
             else _("La fiche est déjà à jour."))
    if ecarts:
        texte += _(" À vérifier à la main : ") + " ; ".join(ecarts) + "."
    messages.success(request, texte)
    return redirect("client", pk=pk)


@ecran
@require_POST
def client_note(request, pk):
    client = get_object_or_404(Client, pk=pk)
    form = NoteForm(request.POST)
    if form.is_valid():
        note = form.save(commit=False)
        note.client, note.auteur = client, request.user
        note.save()
        messages.success(request, _("Échange ajouté à l'historique."))
    else:
        messages.error(request, _("L'échange n'a pas été ajouté : texte manquant."))
    return redirect("client", pk=pk)


@ecran
@require_POST
def client_note_privee(request, pk):
    client = get_object_or_404(Client, pk=pk)
    form = NotePriveeForm(request.POST, instance=client)
    if form.is_valid():
        form.save()
        messages.success(request, _("Note privée enregistrée."))
    return redirect("client", pk=pk)


@ecran
def site_formulaire(request, client_pk=None, pk=None):
    site = get_object_or_404(Site, pk=pk) if pk else None
    client = site.client if site else get_object_or_404(Client, pk=client_pk)
    form = SiteForm(request.POST or None, instance=site)
    if request.method == "POST":
        if "supprimer" in request.POST and site:
            site.delete()
            messages.success(request, _("Site supprimé."))
            return redirect("client_commercial", pk=client.pk)
        if form.is_valid():
            s = form.save(commit=False)
            s.client = client
            s.save()
            messages.success(request, _("Site enregistré."))
            return redirect("client_commercial", pk=client.pk)
    return render(request, "espace/formulaire.html", {
        "form": form, "titre": _("Modifier le site") if site else _("Nouveau site"),
        "sous_titre": client.nom, "retour": f"/clients/{client.pk}/commercial/", "supprimable": bool(site),
        "aide": _("Distance aller-retour par la route depuis %(DEPLACEMENT_DEPART)s.") % {"DEPLACEMENT_DEPART": settings.DEPLACEMENT_DEPART},
        "fil": [(_("Clients"), "/clients/"), (client.nom, f"/clients/{client.pk}/")]})


# --- Contacts ----------------------------------------------------------------

@ecran
def contacts_liste(request):
    q = request.GET.get("q", "").strip()
    liste = Contact.objects.prefetch_related("clients")
    if q:
        liste = liste.filter(Q(nom__icontains=q) | Q(prenom__icontains=q) | Q(email__icontains=q)
                             | Q(telephone__icontains=q) | Q(mobile__icontains=q)
                             | Q(role__icontains=q) | Q(clients__nom__icontains=q)).distinct()
    page = Paginator(liste, 50).get_page(request.GET.get("page"))
    return render(request, "espace/contacts/liste.html", {"page": page, "q": q})


@ecran
def contact_formulaire(request, pk=None):
    contact = get_object_or_404(Contact, pk=pk) if pk else None
    initial = {}
    if not contact and request.GET.get("client"):
        initial["clients"] = [request.GET["client"]]
    form = ContactForm(request.POST or None, instance=contact, initial=initial)
    retour = suivant(request, "/contacts/")
    if request.method == "POST":
        if "supprimer" in request.POST and contact:
            contact.delete()
            messages.success(request, _("Contact supprimé."))
            return redirect(retour)
        if form.is_valid():
            form.save()
            messages.success(request, _("Contact enregistré."))
            return redirect(retour)
    return render(request, "espace/formulaire.html", {
        "form": form, "titre": _("Modifier %(contact)s") % {"contact": contact} if contact else _("Nouveau contact"),
        "retour": retour, "supprimable": bool(contact), "fil": [(_("Contacts"), "/contacts/")],
        "aide": _("La fiche iCloud sera reliée automatiquement quand la synchronisation arrivera (lot 6).")})


# --- Contrats ----------------------------------------------------------------

@ecran
def contrats_liste(request):
    aujourdhui = timezone.localdate()
    vue = request.GET.get("vue", "en_cours")
    filtres = {
        "en_cours": Q(fin__isnull=True) | Q(fin__gte=aujourdhui),
        "a_renouveler": Q(fin__isnull=True) | Q(fin__gte=aujourdhui),
        "suspendus": Q(pk__in=SuspensionContrat.contrats_suspendus(aujourdhui)),
        "echeance": Q(fin__gte=aujourdhui, fin__lte=aujourdhui + timedelta(days=60)),
        "termines": Q(fin__lt=aujourdhui),
        "tous": Q(),
    }
    noms = {"en_cours": _("En cours"), "a_renouveler": _("Échéance sous 30 jours"),
            "suspendus": _("Suspendus"),
            "echeance": _("Fin sous 60 jours"), "termines": _("Terminés"), "tous": _("Tous")}

    def avec_lignes(qs):
        liste = list(qs.select_related("client", "conditions")
                     .prefetch_related("conditions__lignes__article", "suspensions"))
        for c in liste:
            conditions = getattr(c, "conditions", None)
            # Ce que couvre le contrat : ses lignes encore en service (articles du catalogue).
            c.pause = c.suspension_en_cours(aujourdhui)
            c.lignes_en_cours = [l for l in (conditions.lignes.all() if conditions else [])
                                 if not (l.fin and l.fin < aujourdhui)]
            # Échéance : fin de la période en cours, où les lignes se renouvellent (mois, trimestre, an).
            c.echeance = conditions.prochaine_echeance(aujourdhui) if conditions else None
            c.periodicite = conditions.get_periodicite_display() if conditions else ""
        return liste

    limite = aujourdhui + timedelta(days=30)
    a_renouveler = [c for c in avec_lignes(Contrat.objects.filter(filtres["a_renouveler"]))
                    if c.echeance and c.echeance <= limite]
    if vue == "a_renouveler":
        liste = sorted(a_renouveler, key=lambda c: c.echeance)
    else:
        liste = avec_lignes(Contrat.objects.filter(filtres.get(vue, Q())))
    onglets = [(k, noms[k], len(a_renouveler) if k == "a_renouveler" else Contrat.objects.filter(f).count())
               for k, f in filtres.items()]
    total = sum((c.montant_ht or 0 for c in liste), Decimal(0))
    return render(request, "espace/contrats/liste.html", {
        "contrats": liste, "onglets": onglets, "vue": vue, "total": total, "aujourdhui": aujourdhui,
        "contrats_recurrents": option_active("contrats_recurrents")})


def _reprendre_devis(request, contrat, opportunite_pk):
    """Contrat né d'une affaire gagnée : reprend les lignes mensuelles du bon de commande du devis accepté."""
    from commandes.models import BonCommande
    from facturation.contrats import ouvrir_conditions, reprendre_commande
    if not str(opportunite_pk).isdigit():
        return
    bon = (BonCommande.objects.filter(opportunite=opportunite_pk, client=contrat.client, lignes__recurrent=True)
           .exclude(statut=BonCommande.Statut.ANNULE).distinct().first())
    if bon is None:
        return
    try:
        lignes = reprendre_commande(ouvrir_conditions(contrat), bon)
    except ValidationError as e:
        messages.warning(request, _("Lignes mensuelles non reprises : %(raison)s") % {"raison": " ".join(e.messages)})
    else:
        messages.success(request, ngettext("%(n)s ligne mensuelle reprise du devis.",
                                           "%(n)s lignes mensuelles reprises du devis.", len(lignes)) % {"n": len(lignes)})


def _forfait_distance(article, quantite, montant):
    """Valeurs de départ du contrat né d'un article « forfait à distance » : heures, prix, un an."""
    from support.models import fin_forfait_par_defaut
    return {"type": Contrat.Type.HEURES, "intitule": article.libelle, "montant_ht": montant,
            "heures_incluses": article.heures_distance * quantite, "distance_seule": True,
            "fin": fin_forfait_par_defaut(timezone.localdate())}


@ecran
def contrat_formulaire(request, pk=None):
    contrat = get_object_or_404(Contrat, pk=pk) if pk else None
    # La date du jour ne préremplit qu'un nouveau contrat : passée en « initial » à un contrat existant,
    # elle remplacerait sa date de début à l'affichage, puis à l'enregistrement.
    initial = {} if contrat else {"debut": timezone.localdate()}
    if not contrat and request.GET.get("client"):
        initial["client"] = request.GET["client"]
    if not contrat and request.GET.get("opportunite"):
        o = Opportunite.objects.filter(pk=request.GET["opportunite"]).first()
        if o:
            p = o.propositions.filter(statut=Proposition.Statut.ACCEPTEE).first()
            initial.update({
                "client": o.client_id, "intitule": o.intitule,
                "type": Contrat.Type.MAINTENANCE if o.montant_mensuel else Contrat.Type.FORFAIT,
                "montant_ht": (p.total_ponctuel + 12 * p.total_mensuel) if p else o.valeur})
            forfait = p and next((l for l in p.lignes.select_related("article")
                                  if l.article_id and l.article.heures_distance), None)
            if forfait:
                initial.update(_forfait_distance(forfait.article, forfait.quantite, forfait.total))
    if not contrat and str(request.GET.get("article", "")).isdigit():
        article = Article.objects.filter(pk=request.GET["article"], heures_distance__isnull=False).first()
        if article:
            initial.update(_forfait_distance(article, 1, article.prix_vente_ht))
    form = ContratForm(request.POST or None, instance=contrat, initial=initial)
    retour = suivant(request, "/contrats/")
    if request.method == "POST":
        if "supprimer" in request.POST and contrat:
            contrat.delete()
            messages.success(request, _("Contrat supprimé."))
            return redirect(retour)
        if form.is_valid():
            c = form.save()
            messages.success(request, _("Contrat enregistré."))
            if not contrat and request.GET.get("opportunite") and option_active("contrats_recurrents"):
                _reprendre_devis(request, c, request.GET["opportunite"])
                return redirect("facturation_contrat", pk=c.pk)
            return redirect(suivant(request, f"/clients/{c.client_id}/"))
    return render(request, "espace/contrats/formulaire.html", {
        "contrat": contrat, "aujourdhui": timezone.localdate(),
        "form": form, "titre": _("Modifier le contrat") if contrat else _("Nouveau contrat"),
        "retour": retour, "supprimable": bool(contrat), "fil": [(_("Contrats"), "/contrats/")]})


# --- Déplacements ------------------------------------------------------------

@ecran
def deplacements(request):
    tranches = list(TrancheDeplacement.objects.all())
    bas = 0
    for t in tranches:
        t.depuis, t.depuis_aller = bas, Decimal(bas) / 2
        bas = t.jusqu_a_km or bas
    form = CalculDeplacementForm(request.GET or None)
    resultat = None
    if request.GET and form.is_valid():
        d = form.cleaned_data
        prix = prix_deplacement(d["distance"], d["montagne"], d["peage"] or Decimal(0), d["particulier"])
        tranche = tranche_deplacement(d["distance"]) if d["particulier"] else None
        resultat = {"prix": prix, "ttc": d["particulier"], "minimum": tranche.minimum_heures if tranche else None}
    sites = list(Site.objects.select_related("client").filter(distance_ar_km__isnull=False)
                 .order_by("distance_ar_km"))
    for s in sites:
        s.prix = s.prix_deplacement()
    return render(request, "espace/deplacements.html", {
        "depart": settings.DEPLACEMENT_DEPART, "majoration_montagne": settings.DEPLACEMENT_MAJORATION_MONTAGNE,
        "tranches": tranches, "form": form, "resultat": resultat, "sites": sites})


@ecran
def deplacements_grille(request):
    """Modifier toute la grille d'un coup (administrateurs)."""
    if not request.user.is_superuser:
        raise PermissionDenied
    tranches = list(TrancheDeplacement.objects.all())
    zones = ZonesFormSet(request.POST or None, prefix="zones",
                         initial=[HorsZoneForm.valeurs(t) for t in tranches if t.jusqu_a_km])
    dernier = next((HorsZoneForm.valeurs(t) for t in tranches if not t.jusqu_a_km), None)
    au_dela = HorsZoneForm(request.POST or None, prefix="au_dela", initial=dernier)
    if request.method == "POST" and all([zones.is_valid(), au_dela.is_valid()]):
        with transaction.atomic():
            TrancheDeplacement.objects.all().delete()
            TrancheDeplacement.objects.bulk_create(zones.tranches() + [au_dela.tranche()])
        messages.success(request, _("Grille enregistrée. Les déplacements déjà saisis gardent leur prix."))
        return redirect("deplacements")
    return render(request, "espace/deplacements_grille.html", {
        "zones": zones, "au_dela": au_dela, "depart": settings.DEPLACEMENT_DEPART,
        "majoration_montagne": settings.DEPLACEMENT_MAJORATION_MONTAGNE})


# --- Recherche ---------------------------------------------------------------

@ecran
def recherche(request):
    q = request.GET.get("q", "").strip()
    res = {}
    if len(q) >= 2:
        res = {
            "clients": Client.objects.filter(Q(nom__icontains=q) | Q(code__icontains=q) | Q(code_client__icontains=q)
                                             | Q(email__icontains=q)).select_related("logo").defer(
                                                 "logo__contenu", "logo__original")[:10],
            "contacts": Contact.objects.filter(Q(nom__icontains=q) | Q(prenom__icontains=q)
                                               | Q(email__icontains=q)).prefetch_related("clients")[:10],
            "affaires": Opportunite.objects.filter(Q(intitule__icontains=q) | Q(client__nom__icontains=q))
                                           .select_related("client", "etape")[:10],
            "pistes": Piste.objects.filter(Q(nom__icontains=q) | Q(societe__icontains=q)
                                           | Q(contact_nom__icontains=q))[:10],
        }
        # Chacun ne trouve que ce que ses modules lui ouvrent.
        if "relation_client" not in request.modules:
            res.pop("clients"), res.pop("contacts")
        if "commercial" not in request.modules:
            res.pop("affaires"), res.pop("pistes")
    return render(request, "espace/recherche.html", {
        "q": q, "q_global": q, "res": res, "vide": q and not any(len(v) for v in res.values())})

