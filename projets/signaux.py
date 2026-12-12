"""Synchronisation des agendas de planning quand une tâche ou un projet change."""
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_delete
from django.dispatch import receiver

from .models import AgendaPlanning, EvenementAgenda, Projet, Tache


def _concernes_projet(projet):
    ids = {projet.responsable_id, *projet.membres.values_list("pk", flat=True),
           *projet.taches.exclude(assigne=None).values_list("assigne_id", flat=True)}
    ids |= set(EvenementAgenda.objects.filter(projet_id=projet.pk).values_list("agenda__utilisateur_id", flat=True))
    return ids


def _actif():
    from agendas import actif
    return actif() and AgendaPlanning.objects.filter(actif=True).exclude(agenda="").exists()


@receiver(post_save, sender=Tache)
@receiver(post_delete, sender=Tache)
def tache_changee(sender, instance, **kwargs):
    if not _actif():
        return
    from .agenda import apres_validation
    ids = {instance.assigne_id}
    ids |= set(EvenementAgenda.objects.filter(cle=f"tache:{instance.pk}").values_list("agenda__utilisateur_id", flat=True))
    apres_validation(ids)


@receiver(post_save, sender=Projet)
def projet_change(sender, instance, **kwargs):
    if kwargs.get("raw") or not _actif():
        return
    from .agenda import apres_validation
    apres_validation(_concernes_projet(instance))


@receiver(pre_delete, sender=Projet)
def projet_supprime(sender, instance, **kwargs):
    if not _actif():
        return
    from .agenda import apres_validation
    apres_validation(_concernes_projet(instance))


@receiver(m2m_changed, sender=Projet.membres.through)
def membres_changes(sender, instance, action, pk_set, **kwargs):
    if action not in ("post_add", "post_remove", "post_clear") or not isinstance(instance, Projet) or not _actif():
        return
    from .agenda import apres_validation
    apres_validation(_concernes_projet(instance) | set(pk_set or ()))
