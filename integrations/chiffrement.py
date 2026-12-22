"""Chiffrement des clés saisies à l'écran (intégrations, webhook de mise à jour, codes à usage unique).

AES-256-GCM, avec une clé de 256 bits dérivée de DJANGO_SECRET_KEY par HKDF-SHA-512. Le même serveur
chiffre et déchiffre : aucune cryptographie à clé publique n'intervient, donc rien que l'algorithme de
Shor puisse casser, et 256 bits gardent leur marge face à celui de Grover (catégorie 5 du NIST).

DJANGO_SECRET_KEY est rangée chiffrée sur le serveur (docs/secrets.md), hors de la base : une copie de
la base seule ne permet pas de relire les clés. Les anciennes valeurs de SECRET_KEY_FALLBACKS restent
acceptées après un changement de SECRET_KEY, comme les valeurs écrites jusqu'à la 2.6.0 (Fernet,
AES-128). `python manage.py rechiffrer_secrets` réécrit tout avec la clé et le format du moment.
"""
import base64
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA512
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

# Ancien nom du logiciel gardé exprès : le changer rendrait illisibles les clés déjà chiffrées.
CONTEXTE = b"zapram-psa/integrations/cles-api:"
CONTEXTE_V2 = b"vigie-psa/secrets/aes-256-gcm/v2"
PREFIXE_V2 = "v2:"
NONCE = 12


def _secret_keys():
    return [settings.SECRET_KEY, *getattr(settings, "SECRET_KEY_FALLBACKS", [])]


def _aes(secret):
    cle = HKDF(algorithm=SHA512(), length=32, salt=None, info=CONTEXTE_V2).derive(str(secret).encode())
    return AESGCM(cle)


def _fernet(secret):
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(CONTEXTE + str(secret).encode()).digest()))


def chiffrer(valeur, contexte=""):
    """`contexte` : à quoi sert la valeur (ex. « datto/cle »). Il faut redonner le même pour déchiffrer :
    une valeur recopiée sur une autre ligne de la base ne se lit pas."""
    nonce = os.urandom(NONCE)
    corps = _aes(settings.SECRET_KEY).encrypt(nonce, valeur.encode(), contexte.encode())
    return PREFIXE_V2 + base64.urlsafe_b64encode(nonce + corps).decode()


def dechiffrer(jeton, contexte=""):
    """Valeur en clair, ou '' si elle ne se relit plus (SECRET_KEY changée sans fallback)."""
    try:
        if not jeton.startswith(PREFIXE_V2):
            return MultiFernet([_fernet(s) for s in _secret_keys()]).decrypt(jeton.encode()).decode()
        octets = base64.urlsafe_b64decode(jeton[len(PREFIXE_V2):])
    except (InvalidToken, ValueError):
        return ""
    for secret in _secret_keys():
        try:
            return _aes(secret).decrypt(octets[:NONCE], octets[NONCE:], contexte.encode()).decode()
        except (InvalidTag, ValueError):
            continue
    return ""
