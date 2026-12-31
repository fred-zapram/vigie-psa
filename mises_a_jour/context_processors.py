from config.version import VERSION


def version_disponible():
    """Numéro de la dernière version publiée si elle est plus récente que celle installée, sinon chaîne vide."""
    from .models import Reglage
    from .services import plus_recente
    reglage = Reglage.objects.filter(pk=1).only("nouveautes").first()
    derniere = reglage.derniere if reglage else None
    return derniere["version"] if derniere and plus_recente(derniere["version"], VERSION) else ""


def navigation(request):
    """Pastille « nouvelle version » de Réglages › Mises à jour, pour les administrateurs seulement."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and user.is_superuser) or request.path.startswith(("/oidc/", "/sante/")):
        return {}
    return {"nav_mise_a_jour": version_disponible()}
