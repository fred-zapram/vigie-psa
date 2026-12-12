"""Accès à 1Password par un compte de service, avec le SDK officiel `onepassword-sdk`.

Le SDK est asynchrone. Le PSA (Django, workers synchrones) lui garde une boucle asyncio dans un
fil d'exécution à part, créée au premier appel de chaque processus, et un client authentifié par
jeton : l'authentification (~0,5 s) n'a lieu qu'une fois, pas à chaque secret lu.

    from integrations_onepassword import sdk
    coffres = sdk.appeler(jeton, lambda client, op: client.vaults.list())

Les erreurs du SDK deviennent Erreur1Password, un message en français, sans secret.
"""
import asyncio
import os
import threading

from django.utils.translation import gettext as _

from documentation.onepassword import ErreurConnect

NOM_INTEGRATION = "Vigie PSA"
DELAI = 60  # secondes, pour un appel (création d'un coffre comprise)

_verrou = threading.Lock()
_etat = {"pid": None, "boucle": None, "clients": {}}


class Erreur1Password(ErreurConnect):
    """Refus ou panne de 1Password. Hérite d'ErreurConnect : la documentation l'affiche comme avant."""


def module():
    try:
        import onepassword
    except ImportError as e:  # pragma: no cover - dépend de l'image
        raise Erreur1Password(_("La bibliothèque onepassword-sdk n'est pas installée sur ce serveur.")) from e
    return onepassword


def _version():
    try:
        from importlib.metadata import version
        return version("onepassword-sdk")
    except Exception:  # noqa: BLE001
        return "1"


def _boucle():
    """La boucle du processus courant (une nouvelle après un fork de gunicorn)."""
    with _verrou:
        if _etat["pid"] != os.getpid() or _etat["boucle"] is None:
            boucle = asyncio.new_event_loop()
            threading.Thread(target=boucle.run_forever, name="1password", daemon=True).start()
            _etat.update(pid=os.getpid(), boucle=boucle, clients={})
        return _etat["boucle"]


async def _client(jeton):
    client = _etat["clients"].get(jeton)
    if client is None:
        op = module()
        client = await op.Client.authenticate(auth=jeton, integration_name=NOM_INTEGRATION,
                                              integration_version=_version())
        _etat["clients"] = {jeton: client}  # un seul jeton à la fois : l'ancien est oublié
    return client


def traduire(e):
    texte = str(e) or e.__class__.__name__
    bas = texte.lower()
    if "rate limit" in bas or e.__class__.__name__ == "RateLimitExceededException":
        return _("1Password limite le nombre de requêtes : réessayez dans quelques minutes.")
    if ("invalid" in bas and "token" in bas) or "unauthorized" in bas or "authentication" in bas:
        return _("Jeton du compte de service 1Password refusé : vérifiez la variable du serveur.")
    if "permission" in bas or "forbidden" in bas or "not allowed" in bas:
        return _("Le compte de service 1Password n'a pas ce droit (création de coffres, accès au groupe ou au coffre).")
    if "not found" in bas:
        return _("Coffre, élément ou groupe introuvable dans 1Password.")
    return _("1Password a refusé ou ne répond pas : %(detail)s") % {"detail": texte[:200]}


def appeler(jeton, fonction):
    """Exécute `fonction(client, op)` (coroutine) avec un client authentifié, et rend son résultat."""
    if not jeton:
        raise Erreur1Password(_("Jeton du compte de service 1Password absent."))

    async def tache():
        client = await _client(jeton)
        return await fonction(client, module())

    futur = asyncio.run_coroutine_threadsafe(tache(), _boucle())
    try:
        return futur.result(timeout=DELAI)
    except Erreur1Password:
        raise
    except TimeoutError as e:
        futur.cancel()
        raise Erreur1Password(_("1Password ne répond pas.")) from e
    except Exception as e:  # noqa: BLE001 : toutes les erreurs du SDK
        if "auth" in str(e).lower():
            _etat["clients"] = {}  # session expirée : nouvelle authentification au prochain appel
        raise Erreur1Password(traduire(e)) from e
