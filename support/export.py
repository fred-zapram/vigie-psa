"""Export d'un ticket entier : PDF mis en page sur le serveur (WeasyPrint, comme le devis) et Markdown pour une IA.

Deux versions, choisies au moment d'exporter :
- « client » : seulement ce que le client a déjà vu (demande, réponses, ses messages). Aucune note
  interne, aucun événement de suivi, aucune note privée, aucun temps passé ;
- « complète » : tout le fil (notes internes et événements compris), la note privée et le temps passé.
  Réservée à l'équipe : la note privée peut contenir des informations sensibles.
"""
import re
from pathlib import Path

from django.conf import settings
from django.db.models import Sum
from django.template.loader import render_to_string
from django.utils import timezone, translation
from django.utils.formats import date_format
from django.utils.text import slugify
from django.utils.translation import gettext as _

from config.theme import chemin_local, theme_actif
from langues.services import langue_documents

from .models import Message, Ticket, duree_lisible

STATIQUE = Path(settings.BASE_DIR) / "static" / "zapram"
VERSIONS = ("client", "complete")


def _quand(dt, format_="SHORT_DATETIME_FORMAT"):
    return date_format(timezone.localtime(dt), format_) if dt else ""


def _role(m):
    return {Message.Type.CLIENT: _("Client"), Message.Type.REPONSE: _("Réponse"),
            Message.Type.NOTE: _("Note interne"), Message.Type.SYSTEME: _("Événement")}.get(m.type, "")


def _fil(t, complete):
    """Messages du ticket dans l'ordre. Le premier message, copie de la description, n'est pas répété."""
    qs = t.messages.select_related("auteur", "auteur_contact").prefetch_related("pieces_jointes")
    if not complete:
        qs = qs.filter(type__in=(Message.Type.CLIENT, Message.Type.REPONSE))
    messages = list(qs)
    premier = t.messages.order_by("cree_le", "id").first()
    if premier and premier.texte.strip() == (t.description or t.sujet).strip():
        messages = [m for m in messages if m.pk != premier.pk]
    for m in messages:
        m.role = _role(m)
        m.quand = _quand(m.cree_le)
        m.pj = list(m.pieces_jointes.all())
    return messages


def contexte(t, version):
    complete = version == "complete"
    fil = _fil(t, complete)
    proprietes = [
        (_("Statut"), t.get_statut_display()),
        (_("Priorité"), t.get_priorite_display()),
        (_("Type"), t.get_type_display()),
        (_("Canal"), t.get_canal_display()),
    ]
    if t.categorie_id:
        proprietes.append((_("Catégorie"), str(t.categorie)))
    proprietes.append((_("Ouvert le"), _quand(t.cree_le)))
    if t.resolu_le:
        proprietes.append((_("Résolu le"), _quand(t.resolu_le)))
    if t.ferme_le:
        proprietes.append((_("Fermé le"), _quand(t.ferme_le)))
    if t.assigne_id:
        proprietes.append((_("Suivi par"), t.assigne.get_full_name() or t.assigne.get_username()))
    interne = []
    if complete:
        intervenants = [u.get_full_name() or u.get_username() for u in t.intervenants.all() if u.pk != t.assigne_id]
        if intervenants:
            interne.append((_("Intervenants"), ", ".join(intervenants)))
        interne.append((_("Niveau"), t.get_niveau_display()))
        if t.sla_id:
            interne.append((_("SLA"), t.sla.nom))
        if t.premiere_reponse_due or t.premiere_reponse_le:
            interne.append((_("1re réponse"), (_("faite le %(date)s") % {"date": _quand(t.premiere_reponse_le)})
                            if t.premiere_reponse_le else (_("attendue le %(date)s") % {"date": _quand(t.premiere_reponse_due)})))
        if t.resolution_due and not t.resolu_le:
            interne.append((_("Résolution attendue"), _quand(t.resolution_due)))
        interne.append((_("Facturation"), t.mode_facturation_texte))
        if t.etiquettes:
            interne.append((_("Étiquettes"), ", ".join(t.liste_etiquettes)))
        if t.probleme_id:
            interne.append((_("Problème"), f"{t.probleme.reference} · {t.probleme.titre}"))
        if t.fusionne_dans_id:
            interne.append((_("Fusionné dans"), t.fusionne_dans.reference))
        lies = [x.reference for x in t.lie_a.all()]
        if lies:
            interne.append((_("Tickets liés"), ", ".join(lies)))
        if t.satisfaction:
            avis = t.get_satisfaction_display()
            if t.satisfaction_commentaire:
                avis += f" « {t.satisfaction_commentaire} »"
            interne.append((_("Avis du client"), avis))
    note = None
    saisies, total = [], ""
    if complete:
        from .services import note_privee
        n = note_privee(t)
        if n and n.texte.strip():
            note = {"texte": n.texte.strip(), "quand": _quand(n.modifie_le),
                    "par": (n.modifie_par.get_full_name() or n.modifie_par.get_username()) if n.modifie_par else ""}
        qs = t.saisies_temps.select_related("intervenant").order_by("date", "id")
        saisies = [{"date": date_format(s.date, "SHORT_DATE_FORMAT"),
                    "qui": (s.intervenant.get_full_name() or s.intervenant.get_username()) if s.intervenant else "—",
                    "mode": s.get_mode_display(), "reel": duree_lisible(s.duree_reelle_min),
                    "decompte": duree_lisible(s.duree_facturee_min), "description": " ".join(s.description.split()),
                    "facturable": s.facturable} for s in qs]
        total = duree_lisible(qs.aggregate(s=Sum("duree_facturee_min"))["s"] or 0)
    site = t.site
    adresse = " ".join(x for x in (getattr(site, "adresse", ""), getattr(site, "code_postal", ""),
                                   getattr(site, "commune", "")) if x) if site else ""
    return {
        "t": t, "complete": complete, "version": version, "fil": fil,
        "description": (t.description or "").strip(),
        "proprietes": proprietes, "interne": interne, "note": note, "saisies": saisies, "temps_total": total,
        "client": t.client, "demandeur": t.demandeur, "demandeur_email": t.email_contact, "adresse": adresse,
        "societe": settings.PSA_SOCIETE_NOM, "exporte_le": _quand(timezone.now()),
        "statique": STATIQUE.as_uri(), "couleurs": theme_actif()["couleurs"],
        "logo": Path(chemin_local("logo")).as_uri() if chemin_local("logo") else "",
        "termine": t.statut in Ticket.STATUTS_TERMINES,
    }


def _langue(version):
    # La version client peut partir chez le client : langue des documents. La version complète reste
    # dans l'équipe : langue de la personne connectée.
    return langue_documents() if version == "client" else translation.get_language()


def nom_fichier(t, version, extension):
    sujet = slugify(t.sujet)[:50].strip("-") or "ticket"
    suffixe = "" if version == "client" else "-complet"
    return f"{t.reference}-{sujet}{suffixe}.{extension}"


def html_ticket(t, version="client"):
    with translation.override(_langue(version)):
        return render_to_string("support/ticket_pdf.html", contexte(t, version))


def pdf_ticket(t, version="client"):
    """Octets du PDF du ticket entier."""
    from weasyprint import HTML  # import tardif : bibliothèques système (Pango) chargées au besoin

    return HTML(string=html_ticket(t, version), base_url=STATIQUE.as_uri() + "/").write_pdf()


def _citation(texte):
    """Texte d'un message en citation Markdown : ses éventuels titres ou listes ne cassent pas le plan."""
    lignes = (texte or "").strip().replace("\r\n", "\n").split("\n")
    return "\n".join(f"> {l}".rstrip() for l in lignes)


def markdown_ticket(t, version="client"):
    """Le ticket en Markdown, pensé pour être donné à une IA (contexte d'abord, puis le fil daté)."""
    with translation.override(_langue(version)):
        ctx = contexte(t, version)
        for m in ctx["fil"]:
            m.citation = _citation(m.texte)
        ctx["description_citation"] = _citation(ctx["description"] or t.sujet)
        if ctx["note"]:
            ctx["note"]["citation"] = _citation(ctx["note"]["texte"])
        texte = render_to_string("support/ticket_markdown.txt", ctx)
    return re.sub(r"\n{3,}", "\n\n", texte).strip() + "\n"
