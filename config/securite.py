"""Outils de sécurité partagés : adresse IP du visiteur, fichiers servis, adresse de retour."""
import ipaddress

from django.conf import settings
from django.http import FileResponse
from django.utils.http import url_has_allowed_host_and_scheme

# Réseaux privés : un relais HTTPS (Caddy, Traefik, réseau Docker, tunnel) y vit d'ordinaire.
_RESEAUX_PRIVES = tuple(ipaddress.ip_network(r) for r in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "169.254.0.0/16",
    "::1/128", "fc00::/7", "fe80::/10"))


def _ip(texte):
    texte = (texte or "").strip()
    if texte.startswith("[") and "]" in texte:  # [2001:db8::1]:443
        texte = texte[1:texte.index("]")]
    elif texte.count(":") == 1:  # 203.0.113.7:51234
        texte = texte.split(":")[0]
    try:
        ip = ipaddress.ip_address(texte)
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def _de_confiance(ip):
    return any(ip.version == r.version and ip in r for r in _RESEAUX_PRIVES + tuple(settings.PSA_PROXYS_CONFIANCE))


def adresse_ip(request):
    """Adresse IP du visiteur, pour limiter les essais et tenir les journaux.

    « X-Forwarded-For » se lit de droite à gauche : chaque relais y ajoute l'adresse qu'il a vue, et le
    visiteur peut écrire ce qu'il veut à gauche. On retient donc la première adresse, en partant de la
    droite, qui n'est pas celle d'un relais de confiance (réseaux privés et PSA_PROXYS_CONFIANCE).
    Renvoie None si aucune adresse n'est lisible.
    """
    chaine = [_ip(x) for x in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")]
    chaine.append(_ip(request.META.get("REMOTE_ADDR", "")))
    chaine = [ip for ip in chaine if ip is not None]
    for ip in reversed(chaine):
        if not _de_confiance(ip):
            return str(ip)
    # Que des adresses privées : visiteur du réseau local, on garde la plus éloignée du serveur.
    return str(chaine[0]) if chaine else None


# Seuls types affichés dans le navigateur. Tout le reste se télécharge : un SVG ou une page HTML
# ouverts dans l'onglet exécuteraient leur script avec la session de la personne connectée.
TYPES_EN_LIGNE = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf"}
_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"), (b"%PDF-", "application/pdf"))


def _type_reel(fichier):
    """Type lu dans les premiers octets (le type annoncé par l'expéditeur ne prouve rien)."""
    try:
        debut = fichier.read(16)
        fichier.seek(0)
    except (OSError, ValueError, AttributeError):
        return ""
    for signature, type_mime in _SIGNATURES:
        if debut.startswith(signature):
            return type_mime
    if debut[:4] == b"RIFF" and debut[8:12] == b"WEBP":
        return "image/webp"
    return ""


def servir_fichier(fichier, nom, type_mime="", en_ligne=True):
    """Réponse pour un fichier déposé (pièce jointe d'un ticket, annexe d'un devis…).

    Affiché dans le navigateur seulement si son contenu est bien une image ou un PDF ; sinon
    téléchargé, sans type exécutable.
    """
    reel = _type_reel(fichier)
    if en_ligne and reel in TYPES_EN_LIGNE:
        reponse = FileResponse(fichier, as_attachment=False, filename=nom, content_type=reel)
    else:
        annonce = (type_mime or "").split(";")[0].strip().lower()
        douteux = (not annonce or annonce.startswith(("text/", "image/")) or annonce.endswith(("/xml", "+xml"))
                   or any(m in annonce for m in ("html", "script", "svg")))
        sur = "application/octet-stream" if douteux else annonce
        reponse = FileResponse(fichier, as_attachment=True, filename=nom, content_type=reel or sur)
    reponse["X-Content-Type-Options"] = "nosniff"
    if reel != "application/pdf":
        reponse["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return reponse


def adresse_interne(request, cible, defaut):
    """`cible` si c'est une adresse de ce site (« /clients/3/ »), sinon `defaut`. Jamais un autre site."""
    cible = (cible or "").strip()
    if cible.startswith("/") and url_has_allowed_host_and_scheme(cible, allowed_hosts=None):
        return cible
    return defaut
