"""Dossier local (MEDIA_ROOT) : essais et tests, même interface que les serveurs de fichiers."""
import os
import shutil

from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible
from django.utils.translation import gettext as _, gettext_lazy


@deconstructible
class StockageLocal(FileSystemStorage):
    nom_serveur = gettext_lazy("dossier local")

    def dossier_existe(self, nom):
        return os.path.isdir(self.path(nom.strip("/") or "."))

    def preparer_dossier(self, nom, sous_dossiers=()):
        for chemin in (nom.strip("/"), *(f"{nom.strip('/')}/{s}" for s in sous_dossiers)):
            os.makedirs(self.path(chemin), exist_ok=True)

    def remplacer(self, nom, contenu):
        self.delete(nom)
        return self.save(nom, contenu)

    def deplacer(self, source, destination):
        """Renomme un fichier ou un dossier, sans écraser la destination."""
        cible = self.path(destination.strip("/"))
        if os.path.exists(cible):
            raise FileExistsError(destination)
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        shutil.move(self.path(source.strip("/")), cible)

    def tester(self):
        os.makedirs(self.location, exist_ok=True)
        return (_("Fichiers rangés sur ce serveur, dans %(location)s.") % {"location": self.location})
