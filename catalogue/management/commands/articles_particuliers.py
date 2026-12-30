"""Crée les articles de l'assistance aux particuliers : l'heure à domicile déclarée au CESU et les forfaits à distance.
La tranche de 30 min par téléphone s'y ajoute si FACTURATION_ARTICLE_TRANCHE_PARTICULIER donne son code, l'heure sur place
facturée si FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER donne le sien et que `--sur-place-ttc 100` donne son prix.

    python manage.py articles_particuliers --tarif 80 --remise 5:10

Le tarif est celui d'une heure : net pour le CESU, HT pour le reste. `--remise 5:10` baisse de 10 % le forfait de 5 h. Relancer la commande ne modifie ni ne double
un article déjà créé.
"""
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from catalogue.models import Article


def _tarif(texte):
    try:
        tarif = Decimal(texte.replace(",", "."))
    except InvalidOperation:
        raise CommandError("Tarif illisible : écrire par exemple --tarif 80.")
    if not tarif.is_finite() or tarif <= 0:
        raise CommandError("Le tarif doit être positif.")
    return tarif


def _remises(textes):
    """« 5:10 » → {5: 10} : pourcentage retiré du prix du forfait de 5 h."""
    remises = {}
    for texte in textes:
        try:
            heures, taux = texte.split(":")
            heures, taux = int(heures), Decimal(taux.replace(",", "."))
        except (ValueError, InvalidOperation):
            raise CommandError("Remise illisible : écrire par exemple --remise 5:10 (forfait de 5 h, 10 %).")
        if not taux.is_finite() or not 0 <= taux < 100:
            raise CommandError("Une remise se situe entre 0 et 100 %.")
        remises[heures] = taux
    return remises


class Command(BaseCommand):
    help = "Crée l'heure à domicile (CESU) et les forfaits d'assistance à distance."

    def add_arguments(self, parser):
        parser.add_argument("--tarif", required=True, help="Prix d'une heure (net pour le CESU, HT pour les forfaits).")
        parser.add_argument("--heures", nargs="+", type=int, default=[2, 5], help="Forfaits à créer (défaut : 2 5).")
        parser.add_argument("--remise", nargs="+", default=[], metavar="HEURES:POURCENT",
                            help="Remise sur un forfait, par exemple 5:10 pour 10 %% sur celui de 5 h.")

        parser.add_argument("--sur-place-ttc", help="Prix TTC d'une heure sur place facturée à un particulier (TVA 20 %%).")

    def handle(self, *args, tarif, heures, remise, sur_place_ttc=None, **options):
        tarif, remises = _tarif(tarif), _remises(remise)
        reference_sur_place = settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER
        if sur_place_ttc and not reference_sur_place:
            raise CommandError("Donner d'abord le code de l'article dans FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER.")
        if inconnus := sorted(set(remises) - set(heures)):
            raise CommandError(f"Remise sur un forfait qui n'est pas créé : {inconnus[0]} h.")
        articles = [("SUPPORT-CESU", {
            "libelle": "Assistance informatique à domicile", "unite": Article.Unite.HEURE, "prix_vente_ht": tarif,
            "taux_tva": Decimal("0"),
            "description": "Heure à domicile déclarée au CESU par le client. Le prix est le taux horaire net, sans TVA. "
                           "Déplacement en plus, selon la grille."})]
        if settings.FACTURATION_ARTICLE_TRANCHE_PARTICULIER:
            articles.append((settings.FACTURATION_ARTICLE_TRANCHE_PARTICULIER, {
                "libelle": "Assistance téléphonique, tranche de 30 min", "unite": Article.Unite.FORFAIT,
                "prix_vente_ht": (tarif / 2).quantize(Decimal("0.01")), "decimales": Article.Decimales.NON,
                "description": "Assistance par téléphone et prise en main à distance d'un particulier. Toute tranche "
                               "de 30 min entamée est due."}))
        if sur_place_ttc:
            articles.append((reference_sur_place, {
                "libelle": "Intervention informatique à domicile", "unite": Article.Unite.HEURE,
                "prix_vente_ht": (_tarif(sur_place_ttc) / Decimal("1.2")).quantize(Decimal("0.01")),
                "description": "Heure sur place facturée à un particulier, une heure minimum, déplacement en plus."}))
        for h in heures:
            if h <= 0:
                raise CommandError("Les heures d'un forfait doivent être positives.")
            articles.append((f"FORFAIT-DISTANCE-{h}H", {
                "libelle": f"Forfait d'assistance à distance {h} h", "unite": Article.Unite.FORFAIT,
                "prix_vente_ht": (tarif * h * (100 - remises.get(h, 0)) / 100).quantize(Decimal("0.01")), "heures_distance": h, "decimales": Article.Decimales.NON,
                "description": f"{h} h d'assistance par téléphone et prise en main à distance, valables un an, "
                               "décomptées par tranche de 30 min entamée."}))
        for reference, valeurs in articles:
            article, cree = Article.objects.get_or_create(
                reference=reference, defaults={"type": Article.Type.SERVICE, **valeurs})
            etat = "créé" if cree else "déjà là, laissé tel quel"
            self.stdout.write(f"{reference} : {etat} ({article.prix_vente_ht} €)")
