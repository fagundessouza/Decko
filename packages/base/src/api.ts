import {
  esquecer as esquecerSessaoDoAparelho,
  guardar as guardarSessaoDoAparelho,
} from "./sessaoGuardada";
import { session } from "./session";

/* Vazio em desenvolvimento e quando front e API moram no mesmo domínio: aí o caminho é
 * relativo e quem encaminha é o proxy do Vite ou o servidor da frente.
 *
 * Preenchido quando a tela é servida de outro lugar — a Vercel, por exemplo — e a API
 * responde num domínio próprio. O prefixo `VITE_` não é enfeite: só variável com ele
 * chega ao pacote montado. */
const ORIGEM = import.meta.env.VITE_API_URL?.replace(/\/$/, "") ?? "";

// Prefixo da API, não de um módulo: cada módulo é montado sob o próprio nome.
const BASE = `${ORIGEM}/api/v1`;
const CORE = `${BASE}/core`;

export interface Credentials {
  tenantSlug: string;
  email: string;
  password: string;
}

export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  last_login_at: string | null;
  /** Quem entrou com a senha que o dono escolheu ainda não é dono da própria credencial. */
  must_change_password: boolean;
  /** Se tem PIN, nunca qual é. */
  tem_pin: boolean;
}

export interface TenantSummary {
  id: string;
  name: string;
  slug: string;
}

export interface TenantProfile {
  id: string;
  name: string;
  slug: string;
  cnpj: string | null;
  registro_mapa: string | null;
  crea: string | null;
  cda: string | null;
  inscricao_estadual: string | null;
  inscricao_municipal: string | null;
  rodape: string | null;
}

export interface SessionInfo {
  user: UserSummary;
  tenant: TenantSummary;
  permissions: string[];
  /** Quem vende o Decko enxerga quem o usa. Nenhum papel concede isto, e nenhuma tela o
   *  liga: a marca é posta pela linha de comando do servidor. Aqui ela só faz o menu
   *  existir — quem guarda a área é o servidor, que confere no banco a cada requisição.
   *  Ver docs/adr/0021-nivel-de-plataforma.md. */
  is_platform_admin: boolean;
  /** Módulos contratados por esta empresa. Ter a permissão de um módulo não implica
   *  que a empresa o tenha — quem decide é a ativação. */
  active_modules: string[];
}

interface TokenPayload {
  access_token: string;
  refresh_token: string;
  expires_in: number;
}

/** A chamada não chegou ao servidor. É diferente de o servidor ter dito não.
 *
 * `fetch` recusa com `TypeError` quando não há rede, quando o DNS não resolve e quando o
 * servidor está fora. Nenhum desses casos significa que a sessão acabou — e tratá-los
 * como tal apagaria a sessão de quem só entrou num lugar sem sinal.
 */
export class SemRedeError extends Error {
  readonly causa?: unknown;

  constructor(causa?: unknown) {
    super("Sem conexão com o servidor.");
    this.name = "SemRedeError";
    this.causa = causa;
  }
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

/** Extrai a mensagem do corpo de erro do FastAPI, que varia entre 401 e 422. */
async function messageFrom(response: Response, fallback: string): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail) && body.detail[0]?.msg) return body.detail[0].msg;
  } catch {
    /* resposta sem JSON */
  }
  return fallback;
}

function storeTokens(payload: TokenPayload): void {
  session.setAccessToken(payload.access_token);
  session.setRefreshToken(payload.refresh_token);
}

export async function login(credentials: Credentials): Promise<SessionInfo> {
  const response = await fetch(`${CORE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      tenant_slug: credentials.tenantSlug.trim().toLowerCase(),
      email: credentials.email.trim(),
      password: credentials.password,
    }),
  });

  if (!response.ok) {
    throw new ApiError(
      await messageFrom(response, "Não foi possível entrar. Tente novamente."),
      response.status,
    );
  }

  storeTokens(await response.json());
  const slug = credentials.tenantSlug.trim().toLowerCase();
  session.setTenantSlug(slug);

  const info = await fetchSession();
  // O seletor de empresa lembra o que já entrou neste aparelho; o servidor não guarda
  // nem responde essa lista — ver docs/adr/0012-troca-de-empresa.md.
  session.rememberCompany({ slug, name: info.tenant.name });
  return info;
}

/** Entra em outra empresa, encerrando antes a sessão da atual.
 *
 * Trocar de empresa **é entrar**: as contas são independentes e os hashes de senha
 * também, então aceitar a sessão de uma como prova para outra faria o token de uma valer
 * na outra. O que a tela poupa é digitar código e e-mail de novo, e perder o contexto.
 *
 * A sessão anterior é revogada primeiro: o `localStorage` guarda um token por vez, e sem
 * isso o da empresa de origem ficaria vivo e sem como ser revogado depois. */
export async function switchCompany(credentials: Credentials): Promise<SessionInfo> {
  await logout();
  return login(credentials);
}

async function requestNewTokens(): Promise<boolean> {
  const token = session.getRefreshToken();
  if (!token) return false;

  let response: Response;
  try {
    response = await fetch(`${CORE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: token }),
    });
  } catch (causa) {
    /* Sem rede não é sessão inválida, e confundir as duas é grave: a sessão seria
     * apagada, e quem está sem sinal ficaria com uma tela de entrada que não tem como
     * responder. O token continua guardado, esperando a rede voltar. */
    throw new SemRedeError(causa);
  }

  if (!response.ok) {
    session.clear();
    return false;
  }

  storeTokens(await response.json());
  return true;
}

/* Renovação em voo único: quem chegar enquanto uma está em curso espera a mesma. */
let renovando: Promise<boolean> | null = null;

/** Troca o refresh token por um novo par. Devolve false quando a sessão não vale mais.
 *
 * O refresh token é rotativo: usá-lo invalida o anterior. Duas renovações simultâneas
 * levavam o mesmo token, e a segunda recebia 401 por ele já ter sido consumido — caindo
 * no `session.clear()` abaixo, que apagava o par recém-emitido e derrubava uma sessão
 * perfeitamente válida.
 *
 * Não é hipótese: uma tela que carrega várias listas em paralelo faz todas expirarem
 * juntas e renovarem juntas. No campo, isso é o operador sendo deslogado no meio da
 * aplicação. Compartilhar a chamada em curso faz as concorrentes esperarem o mesmo
 * resultado, e só um token é consumido.
 */
function refresh(): Promise<boolean> {
  renovando ??= requestNewTokens().finally(() => {
    renovando = null;
  });
  return renovando;
}

/** Faz a chamada e, em caso de token expirado, renova uma vez e repete. */
async function authedFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const call = (): Promise<Response> =>
    fetch(`${BASE}${path}`, {
      ...init,
      headers: {
        ...init.headers,
        Authorization: `Bearer ${session.getAccessToken() ?? ""}`,
      },
    });

  const response = await call();
  if (response.status !== 401) return response;

  // Uma única tentativa: repetir em laço transformaria sessão expirada em loop infinito.
  if (!(await refresh())) return response;
  return call();
}

/** Chamada autenticada para qualquer módulo, com renovação automática do token. */
export async function authedRequest(
  path: string,
  options: { method?: string; body?: unknown } = {},
): Promise<Response> {
  const init: RequestInit = { method: options.method ?? "GET" };
  if (options.body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(options.body);
  }

  const response = await authedFetch(path, init);
  if (!response.ok) {
    throw new ApiError(
      await messageFrom(response, "Não foi possível completar a operação."),
      response.status,
    );
  }
  return response;
}

export async function authedJson<T>(
  path: string,
  options: { method?: string; body?: unknown } = {},
): Promise<T> {
  const response = await authedRequest(path, options);
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export async function fetchSession(): Promise<SessionInfo> {
  const response = await authedFetch("/core/auth/me");
  if (!response.ok) {
    throw new ApiError(await messageFrom(response, "Sessão expirada."), response.status);
  }
  const info: SessionInfo = await response.json();
  /* Toda sessão que o servidor confirma é guardada no aparelho, e é daqui que sai a
   * entrada sem rede — fatia 5 da ADR 0022. É aqui, e não só na entrada, porque permissão
   * e módulo da empresa mudam: o aparelho tem de guardar os últimos, não os primeiros.
   * Falha de armazenamento não impede ninguém de trabalhar com rede. */
  await guardarSessaoDoAparelho(info).catch(() => undefined);
  return info;
}

/** Relê a sessão com um token novo em folha.
 *
 * Usada depois de instalar ou desinstalar um aplicativo. O token de acesso carrega as
 * permissões de quando foi emitido; instalar um módulo concede permissões novas ao papel
 * de administrador, e sem renovar o token o menu apareceria com as telas do módulo
 * levando a "permissão necessária" até o próximo login.
 */
export async function renewSession(): Promise<SessionInfo> {
  await refresh();
  return fetchSession();
}

/** Restaura a sessão ao abrir a página, quando existe refresh token guardado. */
export async function restoreSession(): Promise<SessionInfo | null> {
  if (!session.getRefreshToken()) return null;
  if (!(await refresh())) return null;
  try {
    return await fetchSession();
  } catch {
    session.clear();
    return null;
  }
}

export async function logout(): Promise<void> {
  const token = session.getRefreshToken();
  if (token) {
    // O servidor precisa saber da saída para revogar o token; falha de rede não pode
    // impedir a limpeza local, então o erro é ignorado de propósito.
    await fetch(`${CORE}/auth/logout`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: token }),
    }).catch(() => undefined);
  }
  session.clear();
  /* Sair apaga do aparelho o que era da pessoa: sessão, cadastro de cliente, catálogo.
   * A fila fica, porque ela não é cópia — é venda que aconteceu e ainda não subiu. Ver
   * `sessaoGuardada.esquecer`. */
  await esquecerSessaoDoAparelho().catch(() => undefined);
}

/** Identificação da empresa: é o que o Planejamento Operacional imprime no cabeçalho. */
export const tenant = {
  read: (): Promise<TenantProfile> => authedJson("/core/tenant"),

  save: (body: Omit<TenantProfile, "id" | "slug">): Promise<TenantProfile> =>
    authedJson("/core/tenant", { method: "PUT", body }),
};

export interface PapelResumo {
  id: string;
  name: string;
  description: string | null;
}

export interface Papel extends PapelResumo {
  /** O que o papel concede. O dono precisa ver o que está dando antes de dar. */
  permissoes: string[];
}

export interface Membro {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  last_login_at: string | null;
  must_change_password: boolean;
  /** Se tem PIN, nunca qual é. */
  tem_pin: boolean;
  /** O crachá identifica e não é segredo: é um cartão que a loja emite. */
  cracha: string | null;
  papeis: PapelResumo[];
}

/** Quem dá para escolher na troca de operador. Só o nome vem. */
export interface Operador {
  id: string;
  nome: string;
}

/** A equipe da loja: quem opera, e o que cada um alcança.
 *
 * Decisão e motivos: `docs/adr/0020-operador-supervisor-e-papeis.md`. */
export const equipe = {
  papeis: (): Promise<Papel[]> => authedJson("/core/papeis"),

  listar: (): Promise<Membro[]> => authedJson("/core/users"),

  criar: (body: {
    email: string;
    full_name: string;
    senha_inicial: string;
    papeis: string[];
  }): Promise<Membro> => authedJson("/core/users", { method: "POST", body }),

  renomear: (userId: string, full_name: string): Promise<Membro> =>
    authedJson(`/core/users/${userId}`, { method: "PATCH", body: { full_name } }),

  definirPapeis: (userId: string, papeis: string[]): Promise<Membro> =>
    authedJson(`/core/users/${userId}/papeis`, { method: "PUT", body: { papeis } }),

  definirSituacao: (userId: string, ativo: boolean): Promise<Membro> =>
    authedJson(`/core/users/${userId}/situacao?ativo=${ativo}`, { method: "POST" }),

  trocarSenha: (senha_atual: string, nova_senha: string): Promise<void> =>
    authedJson("/core/auth/senha", { method: "POST", body: { senha_atual, nova_senha } }),

  /** Devolve o acesso a quem esqueceu. A pessoa troca ao entrar e as sessões dela caem. */
  redefinirSenha: (userId: string, nova_senha: string): Promise<{ sessoes_encerradas: number }> =>
    authedJson(`/core/users/${userId}/senha`, { method: "POST", body: { nova_senha } }),

  /** A pessoa define o próprio PIN, confirmando com a senha dela. */
  definirPin: (senha: string, pin: string): Promise<void> =>
    authedJson("/core/auth/pin", { method: "PUT", body: { senha, pin } }),

  /** Caminho de quem esqueceu. A senha continua valendo. */
  removerPin: (userId: string): Promise<Membro> =>
    authedJson(`/core/users/${userId}/pin`, { method: "DELETE" }),

  /** O dono emite o crachá: é cartão da loja, não escolha de quem o usa. */
  definirCracha: (userId: string, cracha: string | null): Promise<Membro> =>
    authedJson(`/core/users/${userId}/cracha`, { method: "PUT", body: { cracha } }),
};

/** Uma empresa que usa o Decko, como a plataforma a vê.
 *
 * Só o que a tabela `tenant` já diz. O que está **dentro** de cada empresa — módulos
 * ativos, movimento, gente — não é lido daqui: `tenant` é a própria fronteira do
 * isolamento, e atravessá-la é decisão própria, com motivo próprio. Ver
 * docs/adr/0021-nivel-de-plataforma.md, decisão 3. */
export interface EmpresaDaPlataforma {
  id: string;
  slug: string;
  name: string;
  is_active: boolean;
  created_at: string;
}

/** Um pedido de contato vindo da página pública.
 *
 * `consentimento_em` é separado de `created_at` de propósito: o que a LGPD pede é a prova
 * de **quando** a pessoa concordou, e essa prova não pode depender de a linha ter sido
 * gravada no mesmo instante. `atendido_em` nulo é quem ainda espera resposta. */
export interface LeadDaPlataforma {
  id: string;
  nome: string;
  empresa: string | null;
  email: string;
  telefone: string | null;
  segmento: string | null;
  mensagem: string | null;
  origem: string | null;
  created_at: string;
  consentimento_em: string;
  atendido_em: string | null;
  observacao: string | null;
}

/** A área de quem vende o Decko. Responde 404 para quem não tem a marca: 403 confirmaria
 *  que ela existe. */
export const plataforma = {
  empresas: (): Promise<EmpresaDaPlataforma[]> => authedJson("/core/plataforma/empresas"),

  /** Os pedidos de contato, do mais novo para o mais antigo. */
  leads: (pendentes = false): Promise<LeadDaPlataforma[]> =>
    authedJson(`/core/plataforma/leads${pendentes ? "?pendentes=true" : ""}`),

  /** Marca que alguém já falou com a pessoa, e o que ficou combinado. */
  marcarLead: (
    id: string,
    mudanca: { atendido: boolean; observacao?: string | null },
  ): Promise<LeadDaPlataforma> =>
    authedJson(`/core/plataforma/leads/${id}`, { method: "PUT", body: mudanca }),

  /* A planilha vem como blob, e não como link direto, porque a rota exige o cabeçalho de
   * autenticação — um `<a href>` sairia sem ele e traria 404. Mesmo caminho do exportador
   * da consolidação do agro. */
  baixarLeadsCsv: async (): Promise<void> => {
    const resposta = await authedRequest("/core/plataforma/leads.csv");
    const url = URL.createObjectURL(await resposta.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `leads-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  },
};

/** Quem já consegue assumir a estação pelo PIN. */
export function operadores(): Promise<Operador[]> {
  return authedJson("/core/operadores");
}

/* Troca de operador na estação.
 *
 * Só funciona a partir de uma sessão já autenticada nesta empresa — é o login completo
 * que diz "este aparelho é da loja", e o PIN diz apenas quem está nele agora. Ver
 * `docs/adr/0020-operador-supervisor-e-papeis.md`, decisão 1. */
export async function entrarPorPin(escolha: {
  pin: string;
  user_id?: string;
  cracha?: string;
}): Promise<SessionInfo> {
  const payload: TokenPayload = await authedJson("/core/auth/pin", {
    method: "POST",
    body: escolha,
  });
  storeTokens(payload);
  return fetchSession();
}
