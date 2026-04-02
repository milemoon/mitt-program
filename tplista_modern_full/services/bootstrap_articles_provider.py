
# -*- coding: utf-8 -*-
"""
bootstrap_articles_provider.py

En liten "wiring"-modul som kopplar in MiniArticleProvider i din app med EN rad kod.

Användning (i main.py eller där din App-instans skapas):

    from tplista_modern_full.services.bootstrap_articles_provider import wire_articles_provider
    app = App(...)
    wire_articles_provider(app, db_path='data/tplista.db', default_price_list=None)

Detta sätter app.article_service om det saknas och exponerar:
    - app.all_articles_provider()  --> används av dialogen för att preloada alla artiklar
    - app.find_articles(query)     --> används för sök/autocomplete i andra vyer (valfritt)

Om app.current_project_id är satt (int) så försöker providern hämta artiklar
för projektets prislista automatiskt, annars används default_price_list (om angiven)
eller alla artiklar.
"""
from __future__ import annotations
import types
from typing import Optional

try:
    from .articles_provider import MiniArticleProvider
except Exception:  # pragma: no cover
    # Fallback absolut import
    from tplista_modern_full.services.articles_provider import MiniArticleProvider  # type: ignore


def wire_articles_provider(app, *, db_path: str = 'data/tplista.db', default_price_list: Optional[str] = None) -> None:
    """Koppla in MiniArticleProvider till en befintlig app-instans.

    Skapar app.article_service om den saknas samt binder två metoder direkt på app:
      - all_articles_provider(self)  -> list[dict]
      - find_articles(self, query)   -> list[dict]
    """
    # 1) Skapa/återanvänd provider
    if not hasattr(app, 'article_service') or getattr(app, 'article_service') is None:
        app.article_service = MiniArticleProvider(db_path=db_path, default_price_list=default_price_list)

    # 2) Binder all_articles_provider om den saknas
    if not hasattr(app, 'all_articles_provider') or not callable(getattr(app, 'all_articles_provider')):
        def _all_articles_provider(self):
            # Om app har current_project_id – använd projektspecifik prislista
            proj_id = getattr(self, 'current_project_id', None)
            if proj_id is not None:
                try:
                    return self.article_service.get_all_for_project(int(proj_id))
                except Exception:
                    pass
            # Annars använd default eller alla
            return self.article_service.get_all()
        app.all_articles_provider = types.MethodType(_all_articles_provider, app)

    # 3) Binder find_articles (enkel sök) om den saknas
    if not hasattr(app, 'find_articles') or not callable(getattr(app, 'find_articles')):
        def _find_articles(self, query: str):
            proj_id = getattr(self, 'current_project_id', None)
            if proj_id is not None:
                try:
                    # hämta prislistans namn via provider och sök i den listan
                    # MiniArticleProvider söker i minnet baserat på get_all_for_project
                    # vilket använder db.get_project_price_list om den finns
                    return self.article_service.search(query, None)
                except Exception:
                    pass
            return self.article_service.search(query, None)
        app.find_articles = types.MethodType(_find_articles, app)

