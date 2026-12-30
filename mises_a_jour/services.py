"""Recherche des versions publiées et appel du webhook de redéploiement.

Le journal distant (CHANGELOG.md du dépôt public) est une donnée extérieure : il n'est jamais
interprété comme du HTML brut. Son Markdown est converti puis nettoyé par liste blanche (nh3).
"""
import json
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from datetime import timedelta
from urllib.parse import urlsplit

import markdown
import nh3
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from config.version import VERSION

from .models import Deploiement, Reglage

TAILLE_MAX = 2_000_000  # octets lus au plus dans le journal distant
DELAI = 10  # secondes par opération réseau, pour le journal comme pour le webhook
ECHEANCE = 20  # secondes au plus pour tout l'appel, bien sous le délai de gunicorn (60 s)
_executeur = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mises-a-jour")
RELANCE_POSSIBLE = timedelta(minutes=10)  # un lancement plus ancien sans résultat peut être remplacé
ATTENTE_MAX = timedelta(minutes=60)  # au-delà, un déploiement lancé sans nouvelle version passe « à vérifier »
VERIFICATION_AUTO = timedelta(hours=24)

_SECTION = re.compile(r"^## \[(\d+(?:\.\d+){1,2})\](?:\s*-\s*(\d{4}-\d{2}-\d{2}))?[ \t]*$", re.M)
_GITHUB = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")


class ErreurMiseAJour(Exception):
    """Message prêt à afficher."""


def numero(version):
    """'2.10.0' → (2, 10, 0) ; ce qui n'est pas un numéro compte comme (0,)."""
    try:
        parties = tuple(int(x) for x in str(version).strip().lstrip("vV").split("."))
    except ValueError:
        return (0,)
    return parties + (0,) * (3 - len(parties))


def plus_recente(a, b=VERSION):
    return numero(a) > numero(b)


def source_journal(reglage=None):
    """Adresse du journal des versions publiées : réglage, sinon variable, sinon déduite du dépôt GitHub."""
    reglage = reglage or Reglage.obtenir()
    if reglage.source:
        return reglage.source
    if settings.PSA_MISES_A_JOUR_JOURNAL:
        return settings.PSA_MISES_A_JOUR_JOURNAL
    m = _GITHUB.match(settings.PSA_SOURCE_URL or "")
    return f"https://raw.githubusercontent.com/{m[1]}/{m[2]}/HEAD/CHANGELOG.md" if m else ""


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    """Une redirection n'est jamais suivie : l'adresse réglée est celle qui est appelée."""
    def redirect_request(self, *args, **kwargs):
        return None


_ouvreur = urllib.request.build_opener(_SansRedirection)


def _verifier_adresse(url):
    if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname:
        raise ErreurMiseAJour(_("Adresse invalide : seules les adresses http(s) sont acceptées."))


def _avant_echeance(fonction, *args):
    """Lance `fonction` avec une échéance globale : le délai de urllib ne couvre ni la résolution DNS
    ni un serveur qui envoie au compte-gouttes, et un écran bloqué au-delà du délai de gunicorn
    finit en page blanche (erreur 502 du proxy)."""
    execution = _executeur.submit(fonction, *args)
    try:
        return execution.result(timeout=ECHEANCE)
    except FuturesTimeout:
        raise ErreurMiseAJour(_("Pas de réponse au bout de %(s)s secondes : accès sortant bloqué ou serveur trop lent.")
                              % {"s": ECHEANCE}) from None


def _lire(requete):
    with _ouvreur.open(requete, timeout=DELAI) as r:
        return r.read(TAILLE_MAX).decode("utf-8", "replace")


def _telecharger(url):
    _verifier_adresse(url)
    requete = urllib.request.Request(url, headers={"User-Agent": f"Vigie-PSA/{VERSION}", "Accept": "text/plain, text/markdown, */*"})
    try:
        return _avant_echeance(_lire, requete)
    except urllib.error.HTTPError as e:
        raise ErreurMiseAJour(_("Le journal des versions a répondu %(code)s.") % {"code": e.code}) from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErreurMiseAJour(_("Journal des versions injoignable : %(raison)s.") % {
            "raison": getattr(e, "reason", e)}) from e


def sections(texte):
    """[{"version", "date", "texte"}] de chaque version numérotée du journal, dans l'ordre du fichier.

    La section « Non publié » et les liens de comparaison du bas ([2.3.0]: https://…) sont ignorés."""
    trouvees = list(_SECTION.finditer(texte))
    resultat = []
    for i, m in enumerate(trouvees):
        fin = trouvees[i + 1].start() if i + 1 < len(trouvees) else len(texte)
        corps = texte[m.end():fin]
        corps = re.split(r"^## ", corps, maxsplit=1, flags=re.M)[0]  # section suivante non numérotée
        corps = re.sub(r"^\[[^\]\n]+\]:\s*\S+[ \t]*$", "", corps, flags=re.M).strip()
        resultat.append({"version": m[1], "date": m[2] or "", "texte": corps[:60_000]})
    return resultat


def rechercher():
    """Lit le journal publié et enregistre les versions plus récentes que celle installée."""
    reglage = Reglage.obtenir()
    url = source_journal(reglage)
    reglage.verifie_le = timezone.now()
    try:
        if not url:
            raise ErreurMiseAJour(_("Aucun journal des versions à lire : indiquez son adresse dans les réglages ci-dessous."))
        publiees = sections(_telecharger(url))
        if not publiees:
            raise ErreurMiseAJour(_("Le journal lu ne contient aucune version numérotée (## [x.y.z])."))
    except ErreurMiseAJour as e:
        reglage.erreur = str(e)
        reglage.save(update_fields=["verifie_le", "erreur", "modifie_le"])
        raise
    nouvelles = sorted((s for s in publiees if plus_recente(s["version"])), key=lambda s: numero(s["version"]), reverse=True)
    reglage.erreur = ""
    reglage.nouveautes = nouvelles
    reglage.save(update_fields=["verifie_le", "erreur", "nouveautes", "modifie_le"])
    return nouvelles


_LIEN_RELATIF = re.compile(r"\]\((?![a-z][a-z0-9+.-]*:|#|/)([^)\s]+)\)", re.I)


def en_html(texte):
    """Markdown du journal distant → HTML nettoyé (aucun script, style ni attribut d'événement).

    Un lien relatif du journal (docs/x.md) mène au fichier sur le dépôt de PSA_SOURCE_URL : le guide
    d'une version pas encore installée n'existe pas encore dans le centre d'aide."""
    depot = (settings.PSA_SOURCE_URL or "").rstrip("/")
    if _GITHUB.match(depot + "/"):
        texte = _LIEN_RELATIF.sub(lambda m: f"]({depot}/blob/HEAD/{m[1]})", texte)
    html = markdown.markdown(texte, extensions=["extra", "sane_lists"], output_format="html")
    html = re.sub(r"<(/?)h[1-3]>", r"<\1h4>", html)  # les titres du journal ne dépassent pas ceux de la page
    return nh3.clean(html, link_rel="noopener noreferrer nofollow", url_schemes={"http", "https", "mailto"})


def a_jour_depuis_lancement():
    """Confirme les déploiements lancés : nouvelle version en ligne → « Installé » ; trop long → « À vérifier ».

    « À vérifier » n'est pas définitif : si la version visée arrive plus tard, seule ou comprise dans une
    version plus récente, le déploiement passe à « Installé »."""
    maintenant = timezone.now()
    # « Lancement… » compte aussi : le redéploiement peut arrêter le conteneur avant la fin de l'appel.
    for d in Deploiement.objects.filter(statut__in=(Deploiement.Statut.LANCE, Deploiement.Statut.EN_COURS)):
        if not plus_recente(d.version_cible):
            d.statut, d.termine_le = Deploiement.Statut.INSTALLE, maintenant
            d.message = _("Version %(v)s en ligne.") % {"v": VERSION}
            d.save(update_fields=["statut", "termine_le", "message"])
        elif d.lance_le and maintenant - d.lance_le > ATTENTE_MAX:
            d.statut, d.termine_le = Deploiement.Statut.A_VERIFIER, maintenant
            d.message = _("Toujours en version %(v)s une heure après l'appel du webhook : voir les journaux de la "
                          "plateforme d'hébergement.") % {"v": VERSION}
            d.save(update_fields=["statut", "termine_le", "message"])
    for d in Deploiement.objects.filter(statut=Deploiement.Statut.A_VERIFIER):
        if not plus_recente(d.version_cible):
            d.statut = Deploiement.Statut.INSTALLE
            d.message = _("Arrivée plus tard : comprise dans la version %(v)s, en ligne.") % {"v": VERSION}
            d.save(update_fields=["statut", "message"])
    # La nouvelle version tourne : les nouveautés déjà installées ne sont plus proposées.
    reglage = Reglage.objects.filter(pk=1).first()
    if reglage and reglage.nouveautes:
        restantes = [s for s in reglage.nouveautes if plus_recente(s["version"])]
        if restantes != reglage.nouveautes:
            reglage.nouveautes = restantes
            reglage.save(update_fields=["nouveautes", "modifie_le"])


def appeler_webhook(reglage, deploiement):
    """Appelle le webhook ; renvoie (code HTTP, extrait de la réponse). Lève ErreurMiseAJour."""
    url = reglage.webhook
    if not url:
        raise ErreurMiseAJour(_("Aucun webhook de redéploiement réglé."))
    _verifier_adresse(url)
    entetes = {"User-Agent": f"Vigie-PSA/{VERSION}", "Accept": "application/json, */*"}
    jeton = reglage.jeton
    if jeton:
        nom = reglage.entete or "Authorization"
        entetes[nom] = f"Bearer {jeton}" if nom.lower() == "authorization" and " " not in jeton else jeton
    corps = None
    if reglage.methode == "POST":
        entetes["Content-Type"] = "application/json"
        corps = json.dumps({"evenement": "mise_a_jour", "version_installee": VERSION,
                            "version_visee": deploiement.version_cible}).encode()
    requete = urllib.request.Request(url, data=corps, headers=entetes, method=reglage.methode)

    def appeler():
        with _ouvreur.open(requete, timeout=DELAI) as r:
            return r.status, r.read(2000).decode("utf-8", "replace")
    try:
        return _avant_echeance(appeler)
    except urllib.error.HTTPError as e:
        raise ErreurMiseAJour(_("Le webhook a répondu %(code)s.") % {"code": e.code}) from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErreurMiseAJour(_("Webhook injoignable : %(raison)s.") % {"raison": getattr(e, "reason", e)}) from e


def lancer(deploiement):
    """Passe le déploiement de « Programmé » à « Lancé » (ou « Échec ») en appelant le webhook.

    Le passage à « Lancement… » se fait par une mise à jour conditionnelle : deux tâches planifiées
    simultanées ne peuvent pas appeler le webhook deux fois."""
    with transaction.atomic():
        pris = Deploiement.objects.filter(pk=deploiement.pk, statut=Deploiement.Statut.PROGRAMME).update(
            statut=Deploiement.Statut.EN_COURS, lance_le=timezone.now())
    if not pris:
        return False
    deploiement.refresh_from_db()
    if not plus_recente(deploiement.version_cible):
        deploiement.statut, deploiement.termine_le = Deploiement.Statut.INSTALLE, timezone.now()
        deploiement.message = _("Version %(v)s déjà en ligne : webhook non appelé.") % {"v": VERSION}
        deploiement.save(update_fields=["statut", "termine_le", "message"])
        return True
    try:
        code, reponse = appeler_webhook(Reglage.obtenir(), deploiement)
    except ErreurMiseAJour as e:
        deploiement.statut, deploiement.termine_le, deploiement.message = Deploiement.Statut.ECHEC, timezone.now(), str(e)
        deploiement.code_http = getattr(e.__cause__, "code", None)
        deploiement.save(update_fields=["statut", "termine_le", "message", "code_http"])
        return True
    deploiement.statut, deploiement.code_http = Deploiement.Statut.LANCE, code
    deploiement.message = reponse.strip()[:500]
    deploiement.save(update_fields=["statut", "code_http", "message"])
    return True


def lancer_les_echus():
    """Lance les déploiements programmés dont l'heure est passée (le plus récent seulement)."""
    echus = list(Deploiement.objects.filter(statut=Deploiement.Statut.PROGRAMME, prevu_le__lte=timezone.now())
                 .order_by("-prevu_le", "-pk"))
    if not echus:
        return 0
    for ancien in echus[1:]:
        ancien.statut, ancien.message = Deploiement.Statut.ANNULE, _("Remplacé par un déploiement plus récent.")
        ancien.save(update_fields=["statut", "message"])
    return int(lancer(echus[0]))
