# -*- coding: utf-8 -*-
"""
main.py – kopplar in MiniArticleProvider + aktiverar detaljerad loggning (TRACE)
"""
from tplista_modern_full.app import run

try:
    from tplista_modern_full.app import App  # AppWindow
    from tplista_modern_full.services.bootstrap_articles_provider import wire_articles_provider
    from tplista_modern_full.services.diagnostics import enable_verbose_tracing, diag_log
    _orig_app_init = App.__init__
    def _patched_app_init(self, *args, **kwargs):
        _orig_app_init(self, *args, **kwargs)
        try:
            wire_articles_provider(self, db_path='data/tplista.db', default_price_list=None)
        except Exception as e:
            try:
                print('[wire_articles_provider] misslyckades:', e)
            except Exception:
                pass
        try:
            enable_verbose_tracing(self, level='TRACE')
            diag_log(self, 'OK', 'App init complete (TRACE active)')
        except Exception as e:
            try:
                print('[diagnostics] enable failed:', e)
            except Exception:
                pass
    App.__init__ = _patched_app_init
except Exception as e:
    try:
        print('[main] Kunde inte koppla in provider/logg automatiskt:', e)
    except Exception:
        pass

if __name__ == '__main__':
    run()
