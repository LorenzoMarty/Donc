"""E-mail transacional via Resend (HTTP, sem SDK). Nunca levanta: falha de envio é logada e
engolida — e-mail é efeito colateral, não pode derrubar cadastro, webhook ou cancelamento.
Sem `RESEND_API_KEY` (dev/testes) só loga o envio."""

from __future__ import annotations

import html
import logging
import threading
from collections.abc import Callable

import httpx

from src.config.settings import settings

logger = logging.getLogger("src.email")

RESEND_URL = "https://api.resend.com/emails"


def _layout(title: str, body_html: str, cta: tuple[str, str] | None = None) -> str:
    button = (
        f'<p style="margin:24px 0"><a href="{html.escape(cta[1])}" style="background:#4f46e5;color:#fff;'
        f'padding:12px 20px;border-radius:8px;text-decoration:none;font-weight:600">{html.escape(cta[0])}</a></p>'
        if cta
        else ""
    )
    return (
        '<div style="font-family:Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;color:#1f2937">'
        f'<h1 style="font-size:20px;margin:0 0 16px">{html.escape(title)}</h1>'
        f"{body_html}{button}"
        '<p style="font-size:12px;color:#6b7280;margin-top:32px">Donc ENEM — preparação para Português e Redação.</p>'
        "</div>"
    )


def send_email(*, to: str, subject: str, html_body: str) -> bool:
    if not settings.resend_api_key:
        logger.info("E-mail não enviado (RESEND_API_KEY ausente): to=%s subject=%s", to, subject)
        return False
    try:
        response = httpx.post(
            RESEND_URL,
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={"from": settings.email_from, "to": [to], "subject": subject, "html": html_body},
            timeout=10.0,
        )
        response.raise_for_status()
        return True
    except Exception as exc:  # noqa: BLE001 — e-mail nunca derruba o fluxo chamador
        logger.warning("Falha ao enviar e-mail (to=%s subject=%s): %s: %s", to, subject, type(exc).__name__, exc)
        return False


def fire_and_forget(send: Callable[..., bool], **kwargs) -> None:
    """Envia em thread daemon: webhook/cancelamento nao podem esperar o Resend (o MP reenviaria o
    evento se a resposta demorar). `send_email` ja engole qualquer erro."""
    threading.Thread(target=send, kwargs=kwargs, daemon=True).start()


def _app_url(path: str) -> str:
    origin = settings.frontend_origin.split(",", maxsplit=1)[0].strip().rstrip("/")
    return f"{origin}{path}"


def send_welcome(*, to: str, name: str) -> bool:
    body = f"<p>Oi, {html.escape(name)}! Sua conta foi criada. Bons estudos!</p>"
    return send_email(to=to, subject="Bem-vindo ao Donc", html_body=_layout("Bem-vindo ao Donc", body, ("Começar", _app_url("/dashboard"))))


def send_referral_reward(*, to: str, name: str) -> bool:
    body = (
        f"<p>{html.escape(name)}, uma pessoa que você indicou acabou de assinar o Donc! "
        "Você ganhou 1 crédito de 1 mês grátis. Nossa equipe aplica o crédito em uma próxima cobrança.</p>"
    )
    return send_email(to=to, subject="Sua indicação virou assinatura", html_body=_layout("Indicação confirmada", body, ("Ver meu perfil", _app_url("/perfil"))))


def send_support_reply(*, to: str, name: str, subject: str) -> bool:
    body = (
        f"<p>Oi, {html.escape(name)}. Respondemos o seu chamado &quot;{html.escape(subject)}&quot;. "
        "Abra o Suporte no Donc para ler a resposta e continuar a conversa.</p>"
    )
    return send_email(to=to, subject="Respondemos o seu chamado", html_body=_layout("Resposta do suporte", body, ("Ver resposta", _app_url("/suporte"))))


def send_email_verification(*, to: str, name: str, token: str) -> bool:
    link = _app_url(f"/verificar-email?token={token}")
    body = (
        f"<p>Oi, {html.escape(name)}! Confirme seu e-mail para ativar sua conta e poder assinar. "
        f"O link vale por {settings.email_verification_token_hours} horas e só pode ser usado uma vez.</p>"
        "<p>Se não foi você, ignore este e-mail.</p>"
    )
    return send_email(to=to, subject="Confirme seu e-mail", html_body=_layout("Confirme seu e-mail", body, ("Confirmar e-mail", link)))


def send_streak_reminder(*, to: str, name: str, streak_days: int, unsubscribe_token: str) -> bool:
    optout = _app_url(f"/lembretes/cancelar?token={unsubscribe_token}")
    body = (
        f"<p>Oi, {html.escape(name)}! Você está há <strong>{streak_days} dias</strong> estudando em sequência. "
        "Falta só uma atividade hoje para não perder a sequência. Leva uns minutos.</p>"
        f'<p style="font-size:12px;color:#6b7280">Não quer mais receber estes lembretes? '
        f'<a href="{html.escape(optout)}">Parar de receber</a>.</p>'
    )
    return send_email(
        to=to,
        subject=f"Sua sequência de {streak_days} dias está em risco",
        html_body=_layout("Sua sequência está em risco", body, ("Estudar agora", _app_url("/dashboard"))),
    )


def send_password_reset(*, to: str, name: str, token: str) -> bool:
    link = _app_url(f"/redefinir-senha?token={token}")
    body = (
        f"<p>Oi, {html.escape(name)}. Recebemos um pedido para redefinir sua senha. "
        f"O link vale por {settings.password_reset_token_minutes} minutos e só pode ser usado uma vez.</p>"
        "<p>Se não foi você, ignore este e-mail.</p>"
    )
    return send_email(to=to, subject="Redefinir sua senha", html_body=_layout("Redefinir senha", body, ("Redefinir senha", link)))


def send_payment_approved(*, to: str, name: str) -> bool:
    body = f"<p>{html.escape(name)}, seu pagamento foi aprovado e seu acesso está liberado.</p>"
    return send_email(to=to, subject="Pagamento aprovado", html_body=_layout("Pagamento aprovado", body, ("Acessar", _app_url("/dashboard"))))


def send_payment_failed(*, to: str, name: str, grace_days: int) -> bool:
    body = (
        f"<p>{html.escape(name)}, não conseguimos processar sua cobrança. "
        f"Você mantém o acesso por mais {grace_days} dias — atualize a forma de pagamento para não perdê-lo.</p>"
    )
    return send_email(to=to, subject="Falha na cobrança da sua assinatura", html_body=_layout("Falha na cobrança", body, ("Ver assinatura", _app_url("/assinatura"))))


def send_subscription_canceled(*, to: str, name: str) -> bool:
    body = f"<p>{html.escape(name)}, sua assinatura foi cancelada. Você pode reativá-la quando quiser.</p>"
    return send_email(to=to, subject="Assinatura cancelada", html_body=_layout("Assinatura cancelada", body, ("Reativar", _app_url("/assinatura"))))
