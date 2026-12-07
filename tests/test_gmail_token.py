"""Token do Gmail vencido ou revogado: a fonte é ignorada com mensagem clara (nas duas trilhas), sem derrubar a coleta."""

import pytest
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials

from vagas.coleta import gmail
from vagas.coleta.base import FonteIgnorada


class CredVencida:
    valid, expired, refresh_token = False, True, "r"

    def refresh(self, _):
        raise RefreshError("invalid_grant: Token has been expired or revoked.")


@pytest.fixture
def token_vencido(monkeypatch, tmp_path):
    arq = tmp_path / "gmail_token.json"
    arq.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(gmail, "ARQ_TOKEN", arq)
    monkeypatch.setattr(gmail, "PASTA_CREDENCIAIS", tmp_path)
    monkeypatch.setattr(Credentials, "from_authorized_user_file", classmethod(lambda cls, *a, **k: CredVencida()))
    return arq


def test_token_vencido_vira_fonte_ignorada_com_instrucao(token_vencido):
    with pytest.raises(FonteIgnorada, match="--autorizar"):
        gmail._credenciais()
    assert token_vencido.read_text(encoding="utf-8") == "{}"           # o arquivo do token não é tocado


def test_modo_interativo_cai_no_login_em_vez_de_quebrar(token_vencido, monkeypatch):
    class Nova:
        def to_json(self):
            return '{"novo": true}'

    class Fluxo:
        @staticmethod
        def from_client_secrets_file(*a, **k):
            return type("F", (), {"run_local_server": lambda self, port=0: Nova()})()

    cliente = token_vencido.parent / "cliente.json"
    cliente.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(gmail, "ARQ_CLIENTE", cliente)
    import google_auth_oauthlib.flow as flow
    monkeypatch.setattr(flow, "InstalledAppFlow", Fluxo)
    assert isinstance(gmail._credenciais(interativo=True), Nova)
    assert token_vencido.read_text(encoding="utf-8") == '{"novo": true}'
