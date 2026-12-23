"""Comando administrativo do núcleo.

Cria a primeira empresa e seu usuário administrador. É o único caminho para o sistema sair
do zero: sem empresa cadastrada não há como autenticar, e a API não expõe criação de
empresa sem autenticação justamente para não deixar um cadastro aberto na internet.

Uso:

    uv run decko-admin bootstrap --tenant-name "AgroDrone" --tenant-slug agrodrone \\
        --admin-email nathan@exemplo.com.br --admin-name "Nathan Gomes"

A senha é pedida no terminal. Em execução automatizada, sem terminal para responder, ela
precisa vir em ``DECKO_ADMIN_PASSWORD`` — do contrário o comando fica esperando alguém
digitar e nunca termina.
"""

import argparse
import asyncio
import getpass
import os
import re
import sys
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime

import httpx
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from decko.config import get_settings
from decko.db import SessionFactory, bind_tenant, engine
from decko.modules import discover, import_packages
from decko_modules.core import service
from decko_modules.core.activation import ADMIN_ROLE_NAME
from decko_modules.core.activation import activate as activate_module
from decko_modules.core.breach import SenhaVazadaError, recusar_se_vazada
from decko_modules.core.models import (
    AuditLog,
    Role,
    RolePermission,
    Tenant,
    User,
    UserRole,
)
from decko_modules.core.security import MIN_PASSWORD_LENGTH, hash_password

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

PASSWORD_ENV_VAR = "DECKO_ADMIN_PASSWORD"  # noqa: S105


class BootstrapError(Exception):
    pass


def recusar_email_que_nao_entra(raw: str) -> str:
    """Confere o e-mail com a **mesma** régua do login, antes de criar a conta.

    Sem isto o comando aceitava, por exemplo, `alguem@empresa.local`, criava a empresa e
    a conta inteiras, e a pessoa só descobria na tela de entrada: o `EmailStr` do login
    recusa TLD reservado, e não havia caminho de volta pela interface. Criar conta que
    não consegue entrar é pior do que recusar o cadastro.
    """
    email = raw.strip().lower()
    try:
        return str(TypeAdapter(EmailStr).validate_python(email))
    except ValidationError as exc:
        motivo = exc.errors()[0].get("msg", "formato inválido")
        raise BootstrapError(f"'{raw}' não serve como e-mail de entrada: {motivo}") from exc


def normalize_slug(raw: str) -> str:
    """Converte o que foi digitado em um identificador válido.

    Recusar "AgroDrone" ou "Agro Drone" obrigaria a pessoa a adivinhar um formato que ela
    não tem motivo para conhecer. Normalizar e informar o resultado resolve o caso comum
    sem esconder o que foi gravado.
    """
    without_accents = (
        unicodedata.normalize("NFKD", raw.strip()).encode("ascii", "ignore").decode("ascii")
    )
    hyphenated = re.sub(r"[\s_]+", "-", without_accents.lower())
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9-]", "", hyphenated)).strip("-")


def _read_password() -> str:
    """Lê a senha do ambiente ou pergunta.

    A senha não é aceita como argumento de linha de comando de propósito: argumentos ficam
    no histórico do shell e na lista de processos da máquina.
    """
    from_env = os.environ.get(PASSWORD_ENV_VAR)
    if from_env:
        password = from_env
    else:
        if not sys.stdin.isatty():
            raise BootstrapError(
                f"Sem terminal interativo. Defina {PASSWORD_ENV_VAR} com a senha desejada."
            )
        password = getpass.getpass("Senha do administrador: ")
        if password != getpass.getpass("Repita a senha: "):
            raise BootstrapError("As senhas não conferem.")

    if len(password) < MIN_PASSWORD_LENGTH:
        raise BootstrapError(
            f"A senha precisa ter ao menos {MIN_PASSWORD_LENGTH} caracteres. "
            "Esta conta enxerga todos os dados da empresa."
        )
    return password


def _all_declared_permissions() -> list[str]:
    """Reúne as permissões declaradas nos manifestos dos módulos instalados.

    A fonte é o manifesto, e não uma lista escrita aqui: módulo novo instalado passa a ter
    suas permissões no papel de administrador sem alteração neste arquivo.
    """
    manifests = discover(get_settings().modules_dir)
    return sorted({permission for m in manifests.values() for permission in m.permissions})


async def _bootstrap(
    session: AsyncSession,
    *,
    tenant_name: str,
    tenant_slug: str,
    admin_email: str,
    admin_name: str,
    password: str,
    modules: Sequence[str] = (),
) -> tuple[Tenant, User, int]:
    if not SLUG_PATTERN.match(tenant_slug):
        raise BootstrapError(
            "O identificador da empresa deve conter apenas letras minúsculas, números e "
            "hífens (exemplo: agrodrone-jatai)."
        )

    existing = await session.scalar(select(Tenant).where(Tenant.slug == tenant_slug))
    if existing is not None:
        raise BootstrapError(f"Já existe uma empresa com o identificador '{tenant_slug}'.")

    tenant = Tenant(name=tenant_name, slug=tenant_slug)
    session.add(tenant)
    await session.flush()

    # A partir daqui as gravações são validadas contra esta empresa pelas políticas de RLS.
    await bind_tenant(session, tenant.id)

    permissions = _all_declared_permissions()
    role = Role(
        tenant_id=tenant.id,
        name=ADMIN_ROLE_NAME,
        description="Acesso total aos módulos instalados.",
    )
    session.add(role)
    await session.flush()

    for permission in permissions:
        session.add(RolePermission(tenant_id=tenant.id, role_id=role.id, permission=permission))

    # Antes de guardar: senha que já vazou é adivinhada em segundos, e a do administrador
    # é a que abre tudo. Falha aberta quando a conferência não pode ser feita — ver
    # docs/adr/0011-senha-conhecidamente-vazada.md.
    await recusar_se_vazada(password, habilitada=get_settings().breach_check_enabled)

    user = User(
        tenant_id=tenant.id,
        email=admin_email.strip().lower(),
        full_name=admin_name,
        password_hash=hash_password(password),
        # Quem cadastra a empresa escolhe a senha de entrada de quem vai usá-la, e por isso
        # a conhece. A troca na primeira entrada é o que torna a credencial **da pessoa** —
        # a mesma regra do cadastro pela tela de equipe, que valia para o operador e não
        # valia para o dono. Ver docs/adr/0020-operador-supervisor-e-papeis.md, decisão 6.
        must_change_password=True,
    )
    session.add(user)
    await session.flush()

    session.add(UserRole(tenant_id=tenant.id, user_id=user.id, role_id=role.id))

    # A empresa nasce só com o núcleo. Módulo de segmento é contratado, não presumido —
    # ver docs/adr/0004-ativacao-de-modulo-por-empresa.md.
    for module_name in _validated_modules(modules):
        await activate_module(
            session, tenant_id=tenant.id, module_name=module_name, activated_by=user.id
        )

    session.add(
        AuditLog(
            tenant_id=tenant.id,
            user_id=user.id,
            action="tenant.bootstrap",
            entity="tenant",
            entity_id=str(tenant.id),
            data={
                "slug": tenant.slug,
                "granted_permissions": len(permissions),
                "activated_modules": list(modules),
            },
        )
    )

    return tenant, user, len(permissions)


def _validated_modules(modules: Sequence[str]) -> list[str]:
    """Confere os nomes contra os manifestos em disco.

    Ativar um módulo inexistente gravaria uma linha que nunca casaria com nada e a empresa
    ficaria sem o módulo sem nenhum aviso.
    """
    available = discover(get_settings().modules_dir)
    desconhecidos = [name for name in modules if name not in available]
    if desconhecidos:
        raise BootstrapError(
            f"Módulo não encontrado: {', '.join(desconhecidos)}. "
            f"Disponíveis: {', '.join(sorted(available))}."
        )
    # Obrigatório já vale como ativo; gravar linha para ele seria redundante.
    return [name for name in modules if not available[name].required]


async def _check_slug_available(slug: str) -> None:
    async with SessionFactory() as session, session.begin():
        taken = await session.scalar(select(Tenant).where(Tenant.slug == slug))
    if taken is not None:
        raise BootstrapError(f"Já existe uma empresa com o identificador '{slug}'.")


async def _run_bootstrap(args: argparse.Namespace) -> int:
    # Tudo o que pode ser verificado sem a senha é verificado antes de pedi-la. Pedir
    # primeiro faria a pessoa digitar a senha duas vezes para só então saber que o
    # identificador era inválido.
    try:
        slug = normalize_slug(args.tenant_slug)
        if not slug:
            raise BootstrapError(
                f"'{args.tenant_slug}' não produz um identificador válido. "
                "Use letras, números e hífens — por exemplo: agrodrone-jatai."
            )
        if slug != args.tenant_slug:
            print(f"Identificador ajustado de '{args.tenant_slug}' para '{slug}'.")

        email = recusar_email_que_nao_entra(args.admin_email)

        await _check_slug_available(slug)
        password = _read_password()
    except BootstrapError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        await engine.dispose()
        return 1

    try:
        async with SessionFactory() as session, session.begin():
            tenant, user, granted = await _bootstrap(
                session,
                tenant_name=args.tenant_name,
                tenant_slug=slug,
                admin_email=email,
                admin_name=args.admin_name,
                password=password,
                modules=args.modules,
            )
            summary = (tenant.name, tenant.slug, user.email, granted)
    except (BootstrapError, SenhaVazadaError) as exc:
        # A senha vazada chega aqui como as demais recusas: a mensagem dela já é para quem
        # está cadastrando, e um rastro de pilha na tela não ajudaria a escolher outra.
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    name, slug, email, granted = summary
    print(f"Empresa criada:  {name}")
    print(f"Identificador:   {slug}   (use este valor no campo tenant_slug do login)")
    print(f"Administrador:   {email}")
    print(f"Permissões:      {granted} concedidas ao papel '{ADMIN_ROLE_NAME}'")
    return 0


async def _run_status(_: argparse.Namespace) -> int:
    try:
        async with SessionFactory() as session, session.begin():
            total = await session.scalar(select(func.count()).select_from(Tenant))
            rows = (
                await session.execute(
                    select(Tenant.name, Tenant.slug, Tenant.is_active).order_by(Tenant.created_at)
                )
            ).all()
    finally:
        await engine.dispose()

    print(f"Empresas cadastradas: {total}")
    for name, slug, is_active in rows:
        print(f"  {slug:<24} {name:<32} {'ativa' if is_active else 'inativa'}")
    return 0


async def _run_plataforma(args: argparse.Namespace) -> int:
    """Liga ou desliga a marca de administrador da plataforma.

    Só por aqui, de propósito: nenhum papel concede isto e nenhuma tela dá isto. Fosse
    permissão de manifesto, o reconciliador a daria ao papel `Administrador` de **toda**
    empresa, e a conta do cliente ganharia a lista de clientes. Ver
    docs/adr/0021-nivel-de-plataforma.md, decisão 1.
    """
    email = args.email.strip().lower()
    try:
        async with SessionFactory() as session, session.begin():
            tenant = await session.scalar(select(Tenant).where(Tenant.slug == args.tenant_slug))
            if tenant is None:
                print(f"Empresa '{args.tenant_slug}' não encontrada.", file=sys.stderr)
                return 1

            await bind_tenant(session, tenant.id)
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                print(f"'{email}' não existe em '{args.tenant_slug}'.", file=sys.stderr)
                return 1

            user.is_platform_admin = not args.remover

            session.add(
                AuditLog(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    action="user.platform_admin",
                    entity="user_account",
                    entity_id=str(user.id),
                    data={"ligada": user.is_platform_admin},
                )
            )
    finally:
        await engine.dispose()

    estado = "desligada" if args.remover else "ligada"
    print(f"Marca de administrador da plataforma {estado} para {email}.")
    return 0


async def _run_senha(args: argparse.Namespace) -> int:
    """Devolve o acesso a quem se trancou para fora, inclusive o dono da empresa.

    Existe porque a redefinição pela tela precisa de alguém de dentro já autenticado — e
    quando quem esqueceu a senha é o próprio dono, não há esse alguém. Sem este comando, a
    empresa inteira ficaria sem entrada. ADR 0027, decisão 5.

    Não concede poder novo: quem opera o servidor já alcança o banco. O que ele dá é um
    caminho auditado para um poder que já existia — e a linha fica na trilha da empresa.
    """
    email = args.email.strip().lower()
    try:
        senha = _read_password()
    except BootstrapError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        async with SessionFactory() as session, session.begin():
            tenant = await session.scalar(select(Tenant).where(Tenant.slug == args.tenant_slug))
            if tenant is None:
                print(f"Empresa '{args.tenant_slug}' não encontrada.", file=sys.stderr)
                return 1

            await bind_tenant(session, tenant.id)
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                print(f"'{email}' não existe em '{args.tenant_slug}'.", file=sys.stderr)
                return 1

            # Mesma regra da rota: a senha digitada aqui serve para entrar uma vez, e as
            # sessões vivas caem. Quem opera o servidor não precisa ficar sabendo a senha
            # de quem usa o sistema.
            caidas = await service.redefinir_senha(
                session,
                user=user,
                nova_senha=senha,
                breach_check=get_settings().breach_check_enabled,
            )

            session.add(
                AuditLog(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    action="user.password.reset",
                    entity="user_account",
                    entity_id=str(user.id),
                    data={"sessoes_encerradas": caidas, "origem": "cli"},
                )
            )
    except SenhaVazadaError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    print(f"Senha de {email} redefinida. Ela troca ao entrar; {caidas} sessão(ões) encerrada(s).")
    return 0


async def _run_plataforma_lista(_: argparse.Namespace) -> int:
    """Quem tem a marca hoje. Privilégio concentrado precisa ser conferível.

    Visita **uma empresa por vez**, com o isolamento ligado em cada visita, em vez de uma
    consulta só por cima de todas. A consulta por cima não era mais rápida: era vazia.
    `user_account` tem Row Level Security com `FORCE`, e ninguém neste sistema tem
    `BYPASSRLS` — sem empresa amarrada, a política não devolve linha nenhuma, e o comando
    respondia "ninguém administra" com a marca ligada no banco. Ver ADR 0001.
    """
    try:
        async with SessionFactory() as session, session.begin():
            empresas = (
                await session.execute(select(Tenant.id, Tenant.slug).order_by(Tenant.slug))
            ).all()

            rows = []
            for tenant_id, slug in empresas:
                await bind_tenant(session, tenant_id)
                marcados = (
                    await session.execute(
                        select(User.email, User.full_name)
                        .where(User.is_platform_admin.is_(True))
                        .order_by(User.email)
                    )
                ).all()
                rows.extend((slug, email, nome) for email, nome in marcados)
    finally:
        await engine.dispose()

    if not rows:
        print("Ninguém administra a plataforma.")
        return 0

    print(f"Administradores da plataforma: {len(rows)}")
    for slug, email, nome in rows:
        print(f"  {slug:<24} {email:<36} {nome}")
    return 0


async def _run_limpeza(_: argparse.Namespace) -> int:
    """Apaga o IP dos pedidos de contato velhos.

    Existe porque a política de privacidade promete isto, e promessa de política precisa de
    alguém que a cumpra. A função de serviço estava escrita e testada desde 18/11/2026, e
    **nada a chamava** — nem rota, nem comando, nem tarefa. O IP ficava guardado para
    sempre, e a frase "guardado por sessenta dias" seria mentira num documento legal.

    Roda por `systemd` na máquina de produção, ao lado do backup. Ver
    `infra/README.md`.
    """
    try:
        async with SessionFactory() as session, session.begin():
            quantos = await service.esquecer_ip_antigo(session)
    finally:
        await engine.dispose()

    print(f"IP esquecido em {quantos} pedido(s) de contato com mais de {service.DIAS_DE_IP} dias.")
    return 0


async def _run_aviso_de_lead(_: argparse.Namespace) -> int:
    """Avisa que chegou pedido de contato pela página.

    Existe porque o lead caia no banco e **ninguém ficava sabendo**: a página promete "a
    gente entra em contato" e isso dependia de alguém lembrar de abrir a tela. Promessa
    feita a quem deixou o telefone precisa de alguem que a cumpra, e esperar o dono lembrar
    nao e cumprir.

    Roda por `systemd` de cinco em cinco minutos. Na maioria das vezes nao faz nada, que e
    o esperado. Ver `infra/servidor/README.md`.

    **O aviso nao leva nome, e-mail, telefone nem mensagem** — o motivo esta em
    `AvisoDeLead`, no servico do `core`, e ele e a politica de privacidade publicada.
    """
    destino = get_settings().aviso_webhook_url.strip()
    if not destino:
        # Sair com zero, e nao com erro: um servidor sem a variavel definida nao deve
        # acumular falha de timer de cinco em cinco minutos por uma escolha de quem
        # instalou.
        print("Sem destino de aviso configurado (DECKO_AVISO_WEBHOOK_URL). Nada a fazer.")
        return 0

    async def enviar(texto: str) -> None:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resposta = await client.post(
                destino,
                content=texto.encode("utf-8"),
                headers={"Content-Type": "text/plain; charset=utf-8"},
            )
            resposta.raise_for_status()

    try:
        async with SessionFactory() as session, session.begin():
            aviso = await service.avisar_leads_novos(session, enviar)
    except httpx.HTTPError as exc:
        # Falhar alto e de proposito: o systemd marca a unidade como falha, e o proximo
        # ciclo tenta de novo com os mesmos leads, porque nada foi marcado.
        print(f"Aviso nao enviado ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    if aviso is None:
        print("Nenhum pedido de contato novo.")
    else:
        print(f"Avisado: {aviso.quantos} pedido(s) de contato.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="decko-admin", description="Comandos administrativos do Decko."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    bootstrap = sub.add_parser("bootstrap", help="Cria uma empresa e seu usuário administrador.")
    bootstrap.add_argument("--tenant-name", required=True, help="Razão social ou nome fantasia.")
    bootstrap.add_argument(
        "--tenant-slug", required=True, help="Identificador curto usado no login."
    )
    bootstrap.add_argument("--admin-email", required=True)
    bootstrap.add_argument("--admin-name", required=True)
    bootstrap.add_argument(
        "--module",
        action="append",
        default=[],
        dest="modules",
        metavar="NOME",
        help="Módulo a ativar na empresa (repetível). Sem isto, só o núcleo fica ativo.",
    )
    bootstrap.set_defaults(handler=_run_bootstrap)

    status = sub.add_parser("status", help="Lista as empresas cadastradas.")
    status.set_defaults(handler=_run_status)

    plataforma = sub.add_parser(
        "plataforma",
        help="Liga ou desliga a marca de administrador da plataforma de alguém.",
    )
    plataforma.add_argument("--tenant-slug", required=True, help="Empresa onde a conta vive.")
    plataforma.add_argument("--email", required=True)
    plataforma.add_argument(
        "--remover", action="store_true", help="Desliga a marca em vez de ligar."
    )
    plataforma.set_defaults(handler=_run_plataforma)

    senha = sub.add_parser(
        "senha",
        help="Redefine a senha de alguém. Para quem se trancou para fora, o dono inclusive.",
    )
    senha.add_argument("--tenant-slug", required=True, help="Empresa onde a conta vive.")
    senha.add_argument("--email", required=True)
    senha.set_defaults(handler=_run_senha)

    plataforma_lista = sub.add_parser(
        "plataforma-lista", help="Mostra quem administra a plataforma hoje."
    )
    plataforma_lista.set_defaults(handler=_run_plataforma_lista)

    limpeza = sub.add_parser(
        "limpeza",
        help="Apaga o IP dos pedidos de contato com mais de sessenta dias.",
    )
    limpeza.set_defaults(handler=_run_limpeza)

    aviso = sub.add_parser(
        "aviso-de-lead",
        help="Avisa que chegou pedido de contato pela pagina, e marca o que foi avisado.",
    )
    aviso.set_defaults(handler=_run_aviso_de_lead)

    args = parser.parse_args()

    # Importar os pacotes de módulo é o que faz cada um registrar o que o host declara por
    # porta invertida — aqui interessa a carga de semente, que a ativação dispara. Sem
    # isto, cadastrar uma empresa com `--module comercial` a deixaria sem as unidades, e
    # em silêncio. É a mesma coisa que a aplicação faz ao montar as rotas.
    import_packages(get_settings().modules_dir)

    started = datetime.now(UTC)
    exit_code = asyncio.run(args.handler(args))
    if exit_code == 0 and args.command == "bootstrap":
        print(f"Concluído em {(datetime.now(UTC) - started).total_seconds():.1f}s")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
