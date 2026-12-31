"""Écrans des documents de projet. Ouverts à qui a le module Commerce ou Projet : ils servent aux deux."""
from functools import wraps

from django.contrib import messages
from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import format_html
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

import fichiers
from annexes.latex import ErreurCompilation, compilateur
from clients.models import Client
from documentation.vues_plan import contenu_type, editeur
from droits.modules import PAR_CODE
from espace.views import ecran
from support.images_article import ImageRefusee, reencoder

from . import latex, rendu
from .forms import DocumentForm, ModeleForm, SectionModeleForm
from .models import DocumentProjet, ExportDocument, ImageDocument, ModeleDocument
from .plan import PlanDocument

MODULES = frozenset({"commercial", "projet"})
IMAGES_MAX = 60  # par document : elles vivent en base


def ouvert(request):
    return not MODULES.isdisjoint(request.modules)


def acces(vue):
    @ecran
    @wraps(vue)
    def controlee(request, *args, **kwargs):
        if not ouvert(request):
            return render(request, "droits/refus.html", {"module": PAR_CODE["projet"]}, status=403)
        return vue(request, *args, **kwargs)
    return controlee


def _montants(request):
    return "commercial" in request.modules


def _doc(pk):
    return get_object_or_404(DocumentProjet.objects.select_related("client", "devis", "projet", "modele", "auteur"), pk=pk)


def _pdf_permis(request, doc):
    """Le PDF montre les montants du devis : il faut le module Commerce."""
    return _montants(request) or not doc.cite_couts


def _contexte(doc, onglet):
    manques = doc.manques()
    return {"doc": doc, "client": doc.client, "onglet": onglet, "avancement": doc.avancement(),
            "manques": manques, "nb_manques": sum(len(m) for _s, m in manques)}


# --- Création et réglages ---------------------------------------------------------------------------

@acces
def nouveau(request, client):
    client = get_object_or_404(Client, pk=client)
    modeles = list(ModeleDocument.objects.filter(actif=True).prefetch_related("sections"))
    doc = DocumentProjet(client=client)
    form = DocumentForm(request.POST or None, instance=doc, modules=request.modules, initial={
        "auteur": request.user, "devis": request.GET.get("devis"), "projet": request.GET.get("projet"),
        "titre": request.GET.get("titre", "")[:120]})
    choisi = request.POST.get("modele", str(modeles[0].pk) if modeles else "")
    if request.method == "POST" and form.is_valid():
        doc = form.save(commit=False)
        doc.modele = next((m for m in modeles if str(m.pk) == choisi), None)
        doc.save()
        doc.appliquer_modele()
        return redirect("document" if doc.modele else "document_plan", pk=doc.pk)
    return render(request, "documents_projet/nouveau.html", {
        "client": client, "form": form, "choisi": choisi,
        "modeles": [(m, list(dict.fromkeys(s.chapitre for s in m.sections.all()))) for m in modeles]})


@acces
def reglages(request, pk):
    doc = _doc(pk)
    if request.method == "POST" and request.POST.get("supprimer"):
        client = doc.client_id
        doc.delete()
        messages.success(request, _("Document supprimé. Les PDF déjà déposés restent dans le dossier du client."))
        return redirect("client", pk=client)
    form = DocumentForm(request.POST or None, instance=doc, modules=request.modules)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Réglages du document enregistrés."))
        return redirect("document", pk=pk)
    return render(request, "espace/formulaire.html", {
        "form": form, "titre": _("Réglages du document"), "retour": f"/documents/{pk}/", "supprimable": True,
        "fil": [(doc.client.nom, f"/clients/{doc.client_id}/"), (doc.titre, f"/documents/{pk}/")]})


# --- Rédaction --------------------------------------------------------------------------------------

@acces
def edition(request, pk):
    doc = _doc(pk)
    sections = list(doc.sections.all())
    demande = request.POST.get("section") or request.GET.get("section")
    section = next((s for s in sections if str(s.pk) == demande), None)
    if request.method == "POST":
        texte = request.POST.get("contenu", "")
        if demande == "resume":
            doc.resume = texte
            doc.save(update_fields=["resume", "modifie_le"])
            messages.success(request, _("Résumé enregistré."))
        elif section is None:  # retirée du plan entre-temps : le texte saisi n'est pas perdu
            messages.error(request, _("Cette section n'est plus dans le plan. Votre texte est ci-dessous : copiez-le avant de quitter la page."))
            return render(request, "documents_projet/perdu.html", _contexte(doc, "edition") | {"texte": texte}, status=409)
        else:
            section.contenu, section.modifie_par = texte, request.user
            section.save()
            doc.save(update_fields=["modifie_le"])
            messages.success(request, _("« %(intitule)s » enregistrée.") % {"intitule": section.intitule})
        return redirect(f"{request.path}?section={demande}")
    texte = section.contenu if section else doc.resume
    chapitres = []
    for s in sections:
        if not chapitres or chapitres[-1]["nom"] != s.chapitre:
            chapitres.append({"nom": s.chapitre, "sections": []})
        chapitres[-1]["sections"].append(s)
    return render(request, "documents_projet/edition.html", _contexte(doc, "edition") | {
        "section": section, "texte": texte, "chapitres": chapitres, "marque_couts": rendu.COUTS,
        "etat_resume": rendu.base.etat(doc.resume), "apercu": rendu.html(texte, doc, _montants(request)),
        "images": doc.images.defer("contenu")})


@acces
def plan(request, pk):
    doc = _doc(pk)
    if request.POST.get("action") == "enregistrer_modele":
        return _creer_modele(request, doc) or redirect("document_plan", pk=pk)
    return editeur(request, doc, "documents_projet/plan.html", lambda d: _contexte(d, "plan") | {
        "corbeille": d.corbeille.all(), "sans_parties": True, "lien_section": f"/documents/{pk}/?section="},
        PlanDocument)


@acces
@require_POST
def image_ajouter(request, pk):
    """Reçoit une image et renvoie la marque à insérer dans le texte."""
    doc = _doc(pk)
    recu = request.FILES.get("image")
    if doc.images.count() >= IMAGES_MAX:
        return JsonResponse({"erreur": _("Ce document a déjà %(n)s images.") % {"n": IMAGES_MAX}}, status=400)
    try:
        octets, type_mime, _taille = reencoder(recu.read() if recu else b"")
        if type_mime not in ("image/png", "image/jpeg"):  # XeLaTeX ne lit ni WebP ni GIF
            octets, type_mime = _en_png(octets), "image/png"
    except ImageRefusee:
        return JsonResponse({"erreur": _("Image refusée : PNG, JPEG, WebP ou GIF, 10 Mo au plus.")}, status=400)
    nom = " ".join("".join(" " if c in "{}|[]_" else c for c in recu.name.rsplit(".", 1)[0]).split())[:120]
    image = ImageDocument.objects.create(document=doc, nom=nom or _("Image"), contenu=octets, type_mime=type_mime)
    return JsonResponse({"marque": image.marque})


def _en_png(octets):
    import io

    from PIL import Image
    sortie = io.BytesIO()
    with Image.open(io.BytesIO(octets)) as im:
        im.convert("RGBA").save(sortie, "PNG")
    return sortie.getvalue()


@acces
def image(request, pk, image):
    i = get_object_or_404(ImageDocument, pk=image, document_id=pk)
    r = HttpResponse(bytes(i.contenu), content_type=i.type_mime)
    r["X-Content-Type-Options"] = "nosniff"
    r["Cache-Control"] = "private, max-age=86400"
    return r


# --- PDF --------------------------------------------------------------------------------------------

@acces
def pdf(request, pk):
    doc = _doc(pk)
    return render(request, "documents_projet/pdf.html", _contexte(doc, "pdf") | {
        "exports": doc.exports.select_related("cree_par"), "serveur": bool(compilateur()),
        "serveur_fichiers": fichiers.nom_serveur() if fichiers.distant() else "",
        "permis": _pdf_permis(request, doc), "montants": _montants(request),
        "vides": [s for s in doc.sections.all() if not s.contenu.strip()]})


def _reponse(octets, nom, type_mime="application/pdf"):
    r = HttpResponse(octets, content_type=type_mime)
    r.headers["Content-Disposition"] = _disposition(nom)
    r["Cache-Control"] = "no-store"
    return r


def _disposition(nom):
    from django.utils.http import content_disposition_header
    return content_disposition_header(True, nom)


def _refus_montants(request, pk):
    messages.error(request, _("Ce document montre les montants du devis : le PDF demande l'accès au module Commerce."))
    return redirect("document_pdf", pk=pk)


def _erreur(request, e, pk):
    messages.error(request, format_html("{}{}", e, format_html('<pre class="petit">{}</pre>', e.journal) if e.journal else ""))
    return redirect("document_pdf", pk=pk)


@acces
@require_POST
def brouillon(request, pk):
    doc = _doc(pk)
    if not _pdf_permis(request, doc):
        return _refus_montants(request, pk)
    try:
        return _reponse(latex.pdf(doc), latex.nom_pdf(doc, " - " + _("brouillon")))
    except ErreurCompilation as e:
        return _erreur(request, e, pk)


@acces
def source(request, pk):
    doc = _doc(pk)
    if not _pdf_permis(request, doc):
        return _refus_montants(request, pk)
    return _reponse(latex.tex(doc), latex.nom_pdf(doc)[:-4] + ".tex", "application/x-tex; charset=utf-8")


@acces
@require_POST
def deposer(request, pk):
    doc = _doc(pk)
    if not _pdf_permis(request, doc):
        return _refus_montants(request, pk)
    if doc.manques():
        messages.error(request, _("Il reste des zones à compléter : la version finale attend qu'elles soient remplies."))
        return redirect("document_pdf", pk=pk)
    try:
        export = latex.deposer(doc, request.user)
    except ErreurCompilation as e:
        return _erreur(request, e, pk)
    except Exception as e:  # noqa: BLE001 (réseau, droits sur le serveur de fichiers)
        messages.error(request, _("Dépôt dans %(serveur)s impossible : %(e)s") % {"serveur": fichiers.nom_serveur(), "e": e})
        return redirect("document_pdf", pk=pk)
    messages.success(request, _("Version %(n)s déposée : %(chemin)s") % {"n": export.version, "chemin": export.fichier.name})
    return redirect("document_pdf", pk=pk)


@acces
def version(request, pk):
    export = get_object_or_404(ExportDocument.objects.select_related("document"), pk=pk)
    if export.avec_couts and not _montants(request):
        return _refus_montants(request, export.document_id)
    try:
        with export.fichier.open("rb") as f:
            return _reponse(f.read(), export.nom_fichier)
    except OSError:
        messages.error(request, _("Ce PDF n'est plus lisible dans le dossier du client : il a pu être déplacé."))
        return redirect("document_pdf", pk=export.document_id)


# --- Modèles ----------------------------------------------------------------------------------------

def _creer_modele(request, source=None):
    nom = " ".join(request.POST.get("nom", "").split())[:80]
    if not nom:
        messages.error(request, _("Donnez un nom au modèle."))
    elif ModeleDocument.objects.filter(nom__iexact=nom).exists():
        messages.error(request, _("Un modèle porte déjà ce nom."))
    else:
        m = ModeleDocument.nouveau(nom, source)
        messages.success(request, _("Modèle « %(nom)s » créé.") % {"nom": nom})
        return redirect("document_modele", pk=m.pk)
    return None


@acces
def modeles(request):
    if request.method == "POST":
        source = None
        if request.POST.get("source", "").isdigit():
            source = get_object_or_404(ModeleDocument, pk=request.POST["source"])
        return _creer_modele(request, source) or redirect("document_modeles")
    return render(request, "documents_projet/modeles.html", {"modeles": ModeleDocument.objects.annotate(
        nb_sections=Count("sections", distinct=True), nb_documents=Count("documents", distinct=True)).order_by("ordre", "nom")})


@acces
def modele(request, pk):
    m = get_object_or_404(ModeleDocument, pk=pk)
    return editeur(request, m, "documents_projet/modele.html", lambda x: {
        "modele": x, "sans_parties": True, "lien_section": f"/documents/modeles/{pk}/section/", "lien_fin": "/"},
        PlanDocument)


def _fil(m):
    return [(_("Modèles de document"), "/documents/modeles/"), (m.nom, f"/documents/modeles/{m.pk}/")]


@acces
def modele_reglages(request, pk):
    m = get_object_or_404(ModeleDocument, pk=pk)
    if request.method == "POST" and request.POST.get("supprimer"):
        m.delete()
        messages.success(request, _("Modèle supprimé. Les documents déjà créés ne changent pas."))
        return redirect("document_modeles")
    form = ModeleForm(request.POST or None, instance=m)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Modèle enregistré."))
        return redirect("document_modele", pk=pk)
    return render(request, "espace/formulaire.html", {
        "form": form, "titre": _("Réglages du modèle"), "retour": f"/documents/modeles/{pk}/", "supprimable": True,
        "fil": _fil(m)})


@acces
def modele_section(request, pk, section):
    m = get_object_or_404(ModeleDocument, pk=pk)
    s = get_object_or_404(m.sections, pk=section)
    return contenu_type(
        request, s, SectionModeleForm(request.POST or None, instance=s), modele=m, apercu=rendu.html_modele,
        plan_url=f"/documents/modeles/{pk}/", lien_section=f"/documents/modeles/{pk}/section/", fil=_fil(m),
        marque_couts=rendu.COUTS,
        aide=_("Déjà en place à la création d'un document ; {client} et {societe} prennent leur nom. "
               "Les documents déjà commencés gardent leur texte."))
