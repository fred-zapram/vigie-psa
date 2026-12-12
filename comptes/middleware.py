from .views import sante


class SanteMiddleware:
    """Répond à /sante/ avant toute autre vérification.

    Les contrôles de santé (Docker, Coolify) appellent http://127.0.0.1:8000/sante/,
    un nom d'hôte que Django refuserait (ALLOWED_HOSTS ne contient que les noms publics).
    Cette réponse ne lit ni l'hôte ni la session, et ne révèle rien.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/sante/":
            return sante(request)
        return self.get_response(request)


class DoubleAuthentificationObligatoireMiddleware:
    """PSA_MFA_OBLIGATOIRE : un compte local de l'équipe sans double authentification ne voit que
    la page « Sécurité du compte » (pour l'activer), la déconnexion et le choix de la langue.

    Les comptes d'un fournisseur d'identité ne sont pas concernés : le fournisseur l'exige lui-même.
    """
    LIBRES = ("/preferences/securite/", "/deconnexion/", "/preferences/langue/", "/static/", "/sante/",
              "/connexion/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.conf import settings
        if settings.PSA_MFA_OBLIGATOIRE and not getattr(request, "portail", False) \
                and not request.path.startswith(self.LIBRES):
            user = request.user
            from .connexion import est_compte_local, mfa_active
            if user.is_authenticated and est_compte_local(user) and not request.session.get("comptes_mfa_ok"):
                if not mfa_active(user):
                    from django.shortcuts import redirect
                    return redirect("securite")
                request.session["comptes_mfa_ok"] = True
        return self.get_response(request)
