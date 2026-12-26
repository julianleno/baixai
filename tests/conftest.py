import pytest

import painel_motor


@pytest.fixture(autouse=True)
def sem_notificacao(monkeypatch):
    """Os testes terminam downloads de mentira: sem isto, cada um mostra um aviso de verdade no Windows."""
    monkeypatch.setattr(painel_motor, 'notificar', lambda *a: None)
