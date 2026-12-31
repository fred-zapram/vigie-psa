"""Un document suit le devis : à une nouvelle version, il reprend les coûts de celle-ci."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from commercial.models import Proposition

from .models import DocumentProjet


@receiver(post_save, sender=Proposition, dispatch_uid="documents_projet_nouvelle_version")
def suivre_le_devis(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    precedente = (Proposition.objects.filter(opportunite_id=instance.opportunite_id, version__lt=instance.version)
                  .order_by("-version").first())
    if precedente:
        DocumentProjet.objects.filter(devis=precedente).update(devis=instance)
