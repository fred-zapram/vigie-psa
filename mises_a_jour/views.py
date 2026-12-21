"""Réglages › Mises à jour : rechercher les versions publiées, lire leurs nouveautés, programmer le
déploiement (appel d'un webhook de redéploiement réglé par un administrateur)."""
import logging

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import formats, timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from config.version import VERSION
from droits.views import administrateur

from . import services
from .forms import ProgrammerForm, ReglageForm, heure_proposee
from .models import Deploiement, Reglage

log = logging.getLogger(__name__)


def _source_par_defaut():
    vide = Reglage(source="")
    return services.source_journal(vide)


def _quand(d):
    return formats.date_format(timezone.localtime(d), "DATETIME_FORMAT")


@administrateur
def page(request, form_reglage=None, form_programmer=None):
    reglage = Reglage.obtenir()
    services.a_jour_depuis_lancement()
    reglage.refresh_from_db()
    nouveautes = [dict(s, html=services.en_html(s["texte"])) for s in reglage.nouveautes]
    actif = Deploiement.objects.filter(statut__in=Deploiement.ACTIFS).first()
    return render(request, "mises_a_jour/page.html", {
        "reglage": reglage, "version": VERSION, "nouveautes": nouveautes,
        "derniere": nouveautes[0] if nouveautes else None,
        "source": services.source_journal(reglage),
        "actif": actif,
        "historique": Deploiement.objects.exclude(pk=getattr(actif, "pk", None)).select_related("par")[:10],
        "form_programmer": form_programmer or ProgrammerForm(initial={"quand": timezone.localtime(heure_proposee())}),
        "form_reglage": form_reglage or ReglageForm(instance=reglage, source_par_defaut=_source_par_defaut()),
        "webhook_pret": bool(reglage.webhook_chiffre),
    })


@administrateur
def verifier(request):
    """POST : recherche puis retour à la page. GET (adresse ouverte à la main, retour de connexion,
    rechargement) : simple retour à la page, jamais une page blanche « 405 »."""
    if request.method != "POST":
        return redirect("mises_a_jour")
    try:
        nouvelles = services.rechercher()
    except services.ErreurMiseAJour as e:
        messages.error(request, str(e))
    except Exception:  # noqa: BLE001 — une panne imprévue s'affiche, elle ne casse pas la page
        log.exception("Recherche des mises à jour en échec")
        messages.error(request, _("La recherche des mises à jour a échoué. Le détail est dans les journaux du serveur."))
    else:
        if nouvelles:
            messages.success(request, _("Version %(v)s disponible.") % {"v": nouvelles[0]["version"]})
        else:
            messages.success(request, _("Vigie PSA est à jour : la version %(v)s est la plus récente publiée.") % {"v": VERSION})
    suivant = request.POST.get("suivant", "")
    if suivant and url_has_allowed_host_and_scheme(suivant, {request.get_host()}, request.is_secure()):
        return redirect(suivant)
    return redirect("mises_a_jour")


def _nouveau(request, quand):
    """Crée le déploiement (en remplaçant celui déjà programmé), ou None avec un message d'erreur."""
    reglage = Reglage.obtenir()
    if not reglage.webhook_chiffre:
        messages.error(request, _("Réglez d'abord le webhook de redéploiement (plus bas sur cette page)."))
        return None
    derniere = reglage.derniere
    if not derniere or not services.plus_recente(derniere["version"]):
        messages.error(request, _("Aucune nouvelle version à déployer : recherchez d'abord les mises à jour."))
        return None
    # Un lancement qui n'a rien donné au bout de quelques minutes (image pas encore publiée, script arrêté
    # sur la machine) ne bloque plus l'écran pendant une heure : il passe « à vérifier » et l'on peut relancer.
    seuil = timezone.now() - services.RELANCE_POSSIBLE
    Deploiement.objects.filter(statut=Deploiement.Statut.LANCE, lance_le__lt=seuil).update(
        statut=Deploiement.Statut.A_VERIFIER, termine_le=timezone.now(),
        message=_("Pas de nouvelle version en ligne : remplacé par un nouveau lancement."))
    if Deploiement.objects.filter(statut__in=(Deploiement.Statut.EN_COURS, Deploiement.Statut.LANCE)).exists():
        messages.error(request, _("Un déploiement vient d'être lancé : attendez quelques minutes avant de relancer."))
        return None
    Deploiement.objects.filter(statut=Deploiement.Statut.PROGRAMME).update(
        statut=Deploiement.Statut.ANNULE, message=_("Remplacé par une nouvelle programmation."))
    return Deploiement.objects.create(version_cible=derniere["version"], version_depart=VERSION, prevu_le=quand,
                                      par=request.user)


@administrateur
@require_POST
def programmer(request):
    form = ProgrammerForm(request.POST)
    if not form.is_valid():
        return page(request, form_programmer=form)
    d = _nouveau(request, form.cleaned_data["quand"])
    if d:
        messages.success(request, _("Déploiement de la version %(v)s programmé le %(quand)s.") % {
            "v": d.version_cible, "quand": _quand(d.prevu_le)})
    return redirect("mises_a_jour")


@administrateur
@require_POST
def maintenant(request):
    d = _nouveau(request, timezone.now())
    if d:
        services.lancer(d)
        d.refresh_from_db()
        if d.statut == Deploiement.Statut.ECHEC:
            messages.error(request, _("Le déploiement n'a pas pu être lancé : %(message)s") % {"message": d.message})
        else:
            messages.success(request, _("Déploiement de la version %(v)s lancé. Le logiciel redémarre dans quelques "
                                        "minutes ; rechargez ensuite la page.") % {"v": d.version_cible})
    return redirect("mises_a_jour")


@administrateur
@require_POST
def annuler(request, pk):
    d = get_object_or_404(Deploiement, pk=pk)
    if d.statut == Deploiement.Statut.PROGRAMME:
        d.statut, d.message = Deploiement.Statut.ANNULE, _("Annulé par %(nom)s.") % {
            "nom": request.user.get_full_name() or request.user.get_username()}
        d.save(update_fields=["statut", "message"])
        messages.success(request, _("Déploiement programmé annulé."))
    return redirect("mises_a_jour")


@administrateur
@require_POST
def reglages(request):
    reglage = Reglage.obtenir()
    form = ReglageForm(request.POST, instance=reglage, source_par_defaut=_source_par_defaut())
    if not form.is_valid():
        return page(request, form_reglage=form)
    r = form.save(commit=False)
    r.modifie_par = request.user
    r.save()
    messages.success(request, _("Réglages des mises à jour enregistrés."))
    return redirect("mises_a_jour")
