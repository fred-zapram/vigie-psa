"""Préfixes de tickets : l'actuel et les anciens déclarés par SUPPORT_PREFIXES_ANCIENS."""
from django.test import SimpleTestCase

from support.models import PREFIXES_RECONNUS, REF_TICKET, numero_de_reference


class PrefixesTests(SimpleTestCase):
    def test_ancien_prefixe_declare_reconnu(self):
        # config/env_tests.py déclare SUPPORT_PREFIXES_ANCIENS=ZAP
        # TKT est l'actuel ; ASK (versions 1.0 et 1.1) est toujours reconnu, sans rien déclarer.
        self.assertEqual(PREFIXES_RECONNUS, ("TKT", "ASK", "ZAP"))
        self.assertEqual(numero_de_reference("zap-42"), 42)
        self.assertEqual(numero_de_reference("ask-42"), 42)
        self.assertEqual(REF_TICKET.search("RE: [TKT-0007] Wi-Fi").group(1), "0007")
        self.assertEqual(REF_TICKET.search("RE: [ASK-0007] Wi-Fi").group(1), "0007")

    def test_reference_aamm(self):
        # Format actuel : TKT + AAMM de création + numéro global sur 3 chiffres au moins.
        self.assertEqual(numero_de_reference("TKT2612042"), 42)
        self.assertEqual(numero_de_reference("tkt27011234"), 1234)
        self.assertEqual(numero_de_reference("TKT-0042"), 42)
        self.assertEqual(REF_TICKET.search("RE: [TKT2612007] Wi-Fi").group(1), "007")
        self.assertEqual(REF_TICKET.search("Re: TKT27011234 suite").group(1), "1234")
        self.assertIsNone(REF_TICKET.search("Commande TKT26 reçue"))
        self.assertEqual(REF_TICKET.sub("", "[TKT2612007] Wi-Fi").strip(), "Wi-Fi")
