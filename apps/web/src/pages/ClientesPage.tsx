import { useEffect, useState } from "react";

import { Alert } from "@decko/ui";
import { Page, PageHeader } from "@decko/ui";
import { Badge } from "@decko/ui";
import { Button } from "@decko/ui";
import { Card, CardBody, Row } from "@decko/ui";
import { Modal } from "@decko/ui";
import { Select } from "@decko/ui";
import { TextField } from "@decko/ui";
import { clientes } from "@decko/base";
import type { Cliente, ClienteIn, TipoPessoa } from "@decko/base";
import { listar as listarCarteira, salvar as salvarNaCarteira } from "../lib/carteira";
import { EVENTO_FILA } from "../lib/fila";
import { session } from "@decko/base";
import { formatCpfCnpj } from "../lib/documents";

interface Props {
  onBack: () => void;
}

function motivo(cause: unknown, padrao: string): string {
  return cause instanceof Error && cause.message ? cause.message : padrao;
}

/** Campo em branco é ausência, não string vazia: o servidor guarda nulo. */
function ouNulo(valor: string): string | null {
  return valor.trim() === "" ? null : valor.trim();
}

const VAZIO = {
  tipo: "fisica" as TipoPessoa,
  nome: "",
  apelido: "",
  cpf_cnpj: "",
  cpf_cnpj_mascarado: false,
  inscricao_estadual: "",
  email: "",
  telefone: "",
  cep: "",
  logradouro: "",
  numero: "",
  complemento: "",
  bairro: "",
  cidade: "",
  uf: "",
  observacao: "",
};

type Formulario = typeof VAZIO;

function doCliente(cliente: Cliente): Formulario {
  return {
    tipo: cliente.tipo,
    nome: cliente.nome,
    apelido: cliente.apelido ?? "",
    // Documento escondido entra no formulário como veio, e o campo fica só de leitura:
    // deixar editável faria o usuário salvar a máscara por cima do CPF verdadeiro.
    cpf_cnpj: cliente.cpf_cnpj ? formatCpfCnpj(cliente.cpf_cnpj) : "",
    cpf_cnpj_mascarado: cliente.cpf_cnpj_mascarado ?? false,
    inscricao_estadual: cliente.inscricao_estadual ?? "",
    email: cliente.email ?? "",
    telefone: cliente.telefone ?? "",
    cep: cliente.cep ?? "",
    logradouro: cliente.logradouro ?? "",
    numero: cliente.numero ?? "",
    complemento: cliente.complemento ?? "",
    bairro: cliente.bairro ?? "",
    cidade: cliente.cidade ?? "",
    uf: cliente.uf ?? "",
    observacao: cliente.observacao ?? "",
  };
}

/* O cadastro de clientes.
 *
 * Dado pessoal: toda alteração vira linha na trilha de auditoria, e o cadastro não é
 * apagado — desativar tira das telas de lançamento sem deixar venda e nota apontando
 * para o vazio. */
export function ClientesPage({ onBack }: Props) {
  const [lista, setLista] = useState<Cliente[] | null>(null);
  const [busca, setBusca] = useState("");
  const [incluirInativos, setIncluirInativos] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [editando, setEditando] = useState<Cliente | null>(null);
  const [form, setForm] = useState<Formulario>(VAZIO);
  const [aberto, setAberto] = useState(false);

  /* O que ainda não chegou ao servidor, e o que ele recusou. Ver
   * docs/adr/0022-offline-first-as-respostas.md: a divergência aparece, não some. */
  const [pendentes, setPendentes] = useState<Set<string>>(new Set());
  const [recusados, setRecusados] = useState<Map<string, string>>(new Map());
  const [doCache, setDoCache] = useState(false);

  const empresa = session.getTenantSlug();

  function recarregar(termo = busca, inativos = incluirInativos) {
    return listarCarteira(empresa, termo, inativos)
      .then((visao) => {
        setLista(visao.clientes);
        setPendentes(visao.pendentes);
        setRecusados(visao.recusados);
        setDoCache(visao.doCache);
      })
      .catch((cause) => {
        setLista([]);
        setErro(motivo(cause, "Não foi possível carregar os clientes."));
      });
  }

  useEffect(() => {
    void recarregar("", false);
  }, []);

  /* A fila esvazia sozinha em segundo plano; quando isso acontece, a tela precisa parar
   * de mostrar "não enviado" sem a pessoa recarregar nada. */
  useEffect(() => {
    const atualizar = () => void recarregar();
    window.addEventListener(EVENTO_FILA, atualizar);
    return () => window.removeEventListener(EVENTO_FILA, atualizar);
  });

  // Busca no servidor, com uma pausa para não disparar a cada tecla.
  useEffect(() => {
    const id = setTimeout(() => void recarregar(busca, incluirInativos), 250);
    return () => clearTimeout(id);
  }, [busca, incluirInativos]);

  function abrirNovo() {
    setEditando(null);
    setForm(VAZIO);
    setErro(null);
    setAberto(true);
  }

  function abrirEdicao(cliente: Cliente) {
    setEditando(cliente);
    setForm(doCliente(cliente));
    setErro(null);
    setAberto(true);
  }

  async function salvar() {
    setBusy(true);
    setErro(null);
    const corpo: ClienteIn = {
      tipo: form.tipo,
      nome: form.nome.trim(),
      apelido: ouNulo(form.apelido),
      /* O vínculo com a empresa da plataforma não tem campo nesta tela e é mandado de
       * volta como está. O `PUT` substitui o cadastro inteiro: sem isto, editar o
       * telefone de um cliente desligaria a empresa dele da assinatura — em silêncio.
       * Quem liga e desliga é a tela "Meus clientes". Ver ADR 0021, decisão 4. */
      tenant_assinante_id: editando?.tenant_assinante_id ?? null,
      // Documento escondido **não volta**: mandá-lo gravaria a máscara no lugar do CPF.
      // Omitir o campo deixa o servidor com o que já tinha.
      ...(form.cpf_cnpj_mascarado ? {} : { cpf_cnpj: ouNulo(form.cpf_cnpj) }),
      inscricao_estadual: ouNulo(form.inscricao_estadual),
      email: ouNulo(form.email),
      telefone: ouNulo(form.telefone),
      cep: ouNulo(form.cep),
      logradouro: ouNulo(form.logradouro),
      numero: ouNulo(form.numero),
      complemento: ouNulo(form.complemento),
      bairro: ouNulo(form.bairro),
      cidade: ouNulo(form.cidade),
      uf: ouNulo(form.uf),
      observacao: ouNulo(form.observacao),
    };

    try {
      // Sem rede isto entra na fila e a tela segue: é a escrita nascendo no aparelho.
      await salvarNaCarteira(empresa, corpo, editando ?? undefined);
      setAberto(false);
      await recarregar();
    } catch (cause) {
      setErro(motivo(cause, "Não foi possível salvar o cliente."));
    } finally {
      setBusy(false);
    }
  }

  async function alternarAtivo(cliente: Cliente) {
    setBusy(true);
    setErro(null);
    try {
      if (cliente.ativo) await clientes.desativar(cliente.id);
      else await clientes.reativar(cliente.id);
      await recarregar();
    } catch (cause) {
      setErro(motivo(cause, "Não foi possível mudar a situação do cliente."));
    } finally {
      setBusy(false);
    }
  }

  /** As chaves do formulário que guardam texto.
   *
   * `cpf_cnpj_mascarado` é booleano e mora no mesmo objeto, então `keyof Formulario`
   * passou a incluir um campo que não é texto — e `TextField` não aceita booleano. Esta
   * projeção deixa a diferença no tipo, em vez de deixar para o erro em tela. */
  type CampoDeTexto = {
    [K in keyof Formulario]: Formulario[K] extends string ? K : never;
  }[keyof Formulario];

  const campo = (chave: CampoDeTexto) => ({
    value: form[chave],
    onChange: (event: { target: { value: string } }) =>
      setForm((atual) => ({ ...atual, [chave]: event.target.value })),
  });

  return (
    <Page wide>
      <PageHeader
        title="Clientes"
        description="Quem compra de você."
        onBack={onBack}
        action={
          <Button inline onClick={abrirNovo}>
            Novo cliente
          </Button>
        }
      />

      {erro && !aberto && (
        <div className="mb-6">
          <Alert tone="danger">{erro}</Alert>
        </div>
      )}

      {doCache && (
        <div className="mb-6">
          <Alert tone="warn">
            Sem conexão: esta lista é a última que este aparelho guardou. Cadastro novo
            continua funcionando e sobe sozinho quando a rede voltar.
          </Alert>
        </div>
      )}

      <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="flex-1">
          <TextField
            label="Procurar"
            leading="⌕"
            placeholder="Nome, apelido ou CPF/CNPJ"
            value={busca}
            onChange={(event) => setBusca(event.target.value)}
          />
        </div>
        <Button
          variant={incluirInativos ? "secondary" : "ghost"}
          inline
          onClick={() => setIncluirInativos((valor) => !valor)}
        >
          {incluirInativos ? "Ocultar inativos" : "Mostrar inativos"}
        </Button>
      </div>

      {lista === null && <p className="animate-fade text-base text-ink-muted">Carregando…</p>}

      {lista !== null && lista.length === 0 && (
        <Card muted>
          <CardBody className="text-center">
            <p className="text-base text-ink-muted">
              {busca.trim()
                ? "Nenhum cliente com esse nome ou documento."
                : "Nenhum cliente cadastrado ainda."}
            </p>
          </CardBody>
        </Card>
      )}

      {lista !== null && lista.length > 0 && (
        <Card>
          <ul>
            {lista.map((cliente) => (
              <Row key={cliente.id}>
                <button
                  type="button"
                  onClick={() => abrirEdicao(cliente)}
                  className="min-w-0 flex-1 text-left"
                >
                  <span className="block truncate font-medium text-ink">
                    {cliente.nome}
                    {cliente.apelido ? ` · ${cliente.apelido}` : ""}
                  </span>
                  <span className="block truncate text-sm tabular-nums text-ink-muted">
                    {cliente.cpf_cnpj ? formatCpfCnpj(cliente.cpf_cnpj) : "Sem documento"}
                    {cliente.cidade ? ` · ${cliente.cidade}` : ""}
                    {cliente.uf ? `/${cliente.uf}` : ""}
                  </span>
                </button>

                <div className="flex shrink-0 items-center gap-3">
                  {/* A divergência aparece: cadastro que não subiu, e cadastro que o
                      servidor recusou, são estados diferentes e dizem coisas diferentes. */}
                  {recusados.has(cliente.id) && (
                    <Badge tone="danger" icon="!">
                      {recusados.get(cliente.id)}
                    </Badge>
                  )}
                  {pendentes.has(cliente.id) && <Badge tone="warn">Ainda não enviado</Badge>}
                  {!cliente.ativo && <Badge tone="neutral">Inativo</Badge>}
                  <Button
                    variant="ghost"
                    inline
                    disabled={busy}
                    onClick={() => void alternarAtivo(cliente)}
                  >
                    {cliente.ativo ? "Desativar" : "Reativar"}
                  </Button>
                </div>
              </Row>
            ))}
          </ul>
        </Card>
      )}

      <Modal
        open={aberto}
        title={editando ? "Editar cliente" : "Novo cliente"}
        description="O documento é conferido pelo dígito. Cliente de balcão pode ficar sem."
        onClose={() => setAberto(false)}
        footer={
          <div className="flex flex-col gap-3 sm:flex-row sm:justify-end">
            <Button variant="secondary" inline onClick={() => setAberto(false)}>
              Cancelar
            </Button>
            <Button inline loading={busy} disabled={!form.nome.trim()} onClick={() => void salvar()}>
              Salvar
            </Button>
          </div>
        }
      >
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void salvar();
          }}
        >
          {erro && <Alert tone="danger">{erro}</Alert>}

          <Select
            label="Tipo"
            value={form.tipo}
            onChange={(valor) => setForm((atual) => ({ ...atual, tipo: valor as TipoPessoa }))}
            options={[
              { value: "fisica", label: "Pessoa física" },
              { value: "juridica", label: "Empresa" },
            ]}
          />

          <TextField
            label={form.tipo === "juridica" ? "Razão social" : "Nome"}
            required
            {...campo("nome")}
          />
          {form.tipo === "juridica" && (
            <TextField
              label="Nome de fantasia"
              hint="Como a loja é conhecida. A nota sai com a razão social."
              {...campo("apelido")}
            />
          )}

          <TextField
            label={form.tipo === "juridica" ? "CNPJ" : "CPF"}
            hint={
              form.cpf_cnpj_mascarado
                ? "Escondido: você não tem permissão para ver o documento inteiro."
                : "Opcional."
            }
            inputMode="numeric"
            readOnly={form.cpf_cnpj_mascarado}
            {...campo("cpf_cnpj")}
          />
          {form.tipo === "juridica" && (
            <TextField
              label="Inscrição estadual"
              hint='Opcional. "Isento" também vale.'
              {...campo("inscricao_estadual")}
            />
          )}

          <TextField label="E-mail" type="email" {...campo("email")} />
          <TextField label="Telefone" inputMode="tel" {...campo("telefone")} />

          <div className="grid gap-4 sm:grid-cols-[8rem_minmax(0,1fr)]">
            <TextField label="CEP" inputMode="numeric" {...campo("cep")} />
            <TextField label="Logradouro" {...campo("logradouro")} />
          </div>
          <div className="grid gap-4 sm:grid-cols-[8rem_minmax(0,1fr)]">
            <TextField label="Número" {...campo("numero")} />
            <TextField label="Complemento" {...campo("complemento")} />
          </div>
          <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_5rem]">
            <TextField label="Bairro" {...campo("bairro")} />
            <TextField label="Cidade" {...campo("cidade")} />
            <TextField label="UF" maxLength={2} {...campo("uf")} />
          </div>

          <TextField label="Observação" {...campo("observacao")} />
        </form>
      </Modal>
    </Page>
  );
}
