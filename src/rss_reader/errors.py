"""Erros de domínio do leitor RSS, todos com mensagens em pt-BR."""

from __future__ import annotations


class RssError(Exception):
    """Erro de domínio esperado e exibível ao usuário."""


class ValidationError(RssError):
    """Entrada inválida informada pelo usuário ou por um contrato externo."""


class DuplicateFeedError(RssError):
    """A fonte já está cadastrada no backend ativo."""


class FetchError(RssError):
    """Falha de rede, HTTP ou segurança ao buscar uma fonte."""


class InvalidFeedError(RssError):
    """O conteúdo baixado não é um feed RSS/Atom válido."""


class AuthError(RssError):
    """Credenciais do servidor rejeitadas ou ausentes."""


class ServerError(RssError):
    """Resposta inesperada ou operação recusada pelo servidor."""
