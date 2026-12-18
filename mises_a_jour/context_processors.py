from config.version import VERSION


def navigation(request):
    """Pastille « nouvelle version » de Réglages › Mises à jour, pour les administrateurs seulement."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and user.is_superuser) or request.path.startswith(("/admin/", "/oidc/", "/sante/")):
        return {}
    from .models import Reglage
    from .services import plus_recente
    reglage = Reglage.objects.filter(pk=1).only("nouveautes").first()
    derniere = reglage.derniere if reglage else None
    return {"nav_mise_a_jour": derniere["version"] if derniere and plus_recente(derniere["version"], VERSION) else ""}
