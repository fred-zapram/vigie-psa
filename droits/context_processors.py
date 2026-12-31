def modules(request):
    """`modules` dans les gabarits : {% if 'commercial' in modules %} ; `ordre_menu` : rang de chaque module."""
    from django.utils.functional import SimpleLazyObject

    from .modules import menu_replis, ordre_menu
    user = getattr(request, "user", None)
    # Les listes de l'administration ont des noms d'URL comme « clients_client_changelist » : ils ne doivent pas
    # allumer « Clients » dans la barre latérale, où seul « Réglages » est l'entrée en cours.
    route = getattr(request, "resolver_match", None)
    ecran = "" if route is None or route.app_name == "admin" else route.url_name or ""
    return {"ecran_courant": ecran, "modules": getattr(request, "modules", frozenset()),
            "ordre_menu": SimpleLazyObject(lambda: ordre_menu(user)),
            "menu_replis": SimpleLazyObject(lambda: menu_replis(user))}
