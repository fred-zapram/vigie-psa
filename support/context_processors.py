from django.db.models import Q
from django.utils import timezone


def navigation(request):
    """Compteurs du menu Support (écrans de l'équipe seulement)."""
    user = getattr(request, "user", None)
    if getattr(request, "portail", False) or not (user and user.is_authenticated and user.is_staff):
        return {}
    if request.path.startswith(("/admin/", "/oidc/", "/sante/")):
        return {}
    if "support" not in getattr(request, "modules", ()):
        return {}
    from .models import Probleme, TacheTicket, Ticket
    maintenant = timezone.now()
    mes_taches = TacheTicket.ouvertes().filter(assigne=user)
    actifs = Ticket.objects.exclude(statut__in=Ticket.STATUTS_TERMINES).exclude(statut__in=Ticket.STATUTS_EN_PAUSE)
    return {"nav_tickets": actifs.count(),
            "nav_taches_ticket": mes_taches.count(),
            "nav_taches_ticket_retard": mes_taches.filter(echeance__lt=timezone.localdate()).exists(),
            "nav_problemes": Probleme.objects.exclude(statut=Probleme.Statut.RESOLU).count(),
            # Pastille en alerte : échéance dépassée, ou ticket nouveau pas encore qualifié ni assigné.
            "nav_tickets_retard": actifs.filter(Q(resolution_due__lt=maintenant) | Q(
                premiere_reponse_le__isnull=True, premiere_reponse_due__lt=maintenant)).exists()
            or Ticket.objects.exclude(statut__in=Ticket.STATUTS_TERMINES).filter(
                Q(a_qualifier=True) | Q(client__isnull=True) | Q(assigne__isnull=True)).exists()}
