# core/flags.py
from django.core.cache import cache

_TEST_KEY = "core:modo_teste_1h"

def is_test_mode() -> bool:
    return bool(cache.get(_TEST_KEY, False))

def enable_test_mode(hours: int = 2) -> None:
    # liga por X horas (padrão 2h). Ajuste se quiser.
    cache.set(_TEST_KEY, True, timeout=hours * 3600)

def disable_test_mode() -> None:
    cache.delete(_TEST_KEY)
