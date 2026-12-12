"""Codes à usage unique basés sur le temps (TOTP, RFC 6238) : 6 chiffres, pas de 30 s, SHA-1.

C'est le réglage que lisent toutes les applications d'authentification (1Password, Bitwarden,
Google Authenticator, Microsoft Authenticator, l'app Mots de passe d'Apple…).
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

from integrations import chiffrement

PAS = 30
CHIFFRES = 6
TOLERANCE = 1  # un pas avant ou après : horloge du téléphone un peu décalée
NB_CODES_SECOURS = 10


def nouveau_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def chiffrer(secret):
    return chiffrement.chiffrer(secret)


def dechiffrer(jeton):
    return chiffrement.dechiffrer(jeton)


def _octets(secret):
    return base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)


def code(secret, pas):
    mac = hmac.new(_octets(secret), struct.pack(">Q", pas), hashlib.sha1).digest()
    decalage = mac[-1] & 0x0F
    valeur = struct.unpack(">I", mac[decalage:decalage + 4])[0] & 0x7FFFFFFF
    return str(valeur % 10 ** CHIFFRES).zfill(CHIFFRES)


def pas_courant(maintenant=None):
    return int((maintenant if maintenant is not None else time.time()) // PAS)


def verifier(secret, saisie, dernier_pas=0, maintenant=None):
    """Pas accepté (entier) si le code est bon et plus récent que `dernier_pas`, sinon None."""
    saisie = "".join(c for c in str(saisie) if c.isdigit())
    if len(saisie) != CHIFFRES or not secret:
        return None
    courant = pas_courant(maintenant)
    for p in range(courant - TOLERANCE, courant + TOLERANCE + 1):
        if p > dernier_pas and hmac.compare_digest(code(secret, p), saisie):
            return p
    return None


def uri(secret, compte, emetteur):
    """Adresse otpauth:// lue par les applications (QR code)."""
    libelle = quote(f"{emetteur}:{compte}")
    return f"otpauth://totp/{libelle}?" + urlencode(
        {"secret": secret, "issuer": emetteur, "algorithm": "SHA1", "digits": CHIFFRES, "period": PAS})


def qr_svg(contenu):
    """QR code en SVG (balise inline), sombre sur fond transparent (posé sur une carte blanche)."""
    import segno
    return segno.make(contenu, error="m").svg_inline(scale=5, border=2, dark="#0c0f1c", light=None,
                                                     omitsize=True)


def secret_lisible(secret):
    """Le secret par groupes de 4, pour une saisie à la main."""
    return " ".join(secret[i:i + 4] for i in range(0, len(secret), 4))


# --- Codes de secours ---------------------------------------------------------------------------

def nouveaux_codes_secours():
    """(codes en clair à montrer une fois, empreintes à garder)."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"  # sans 0/o, 1/l/i
    clairs = ["".join(secrets.choice(alphabet) for _ in range(10)) for _ in range(NB_CODES_SECOURS)]
    clairs = [f"{c[:5]}-{c[5:]}" for c in clairs]
    return clairs, [_empreinte(c) for c in clairs]


def _empreinte(code_clair, sel=None):
    # PBKDF2 léger (codes de 50 bits d'entropie, à usage unique) : 10 codes se vérifient vite.
    sel = sel or secrets.token_hex(8)
    return f"{sel}${hashlib.pbkdf2_hmac('sha256', code_clair.encode(), sel.encode(), 20_000).hex()}"


def normaliser_code_secours(saisie):
    s = "".join(c for c in str(saisie).lower() if c.isalnum())
    return f"{s[:5]}-{s[5:]}" if len(s) == 10 else ""


def utiliser_code_secours(empreintes, saisie):
    """Empreintes restantes si le code est l'un d'eux (il est alors retiré), sinon None."""
    code_saisi = normaliser_code_secours(saisie)
    if not code_saisi:
        return None
    for i, empreinte in enumerate(empreintes):
        sel = empreinte.partition("$")[0]
        if hmac.compare_digest(_empreinte(code_saisi, sel), empreinte):
            return empreintes[:i] + empreintes[i + 1:]
    return None
