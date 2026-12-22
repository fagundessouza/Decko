import { useEffect, useState } from "react";

import { dateTimeBr, plataforma } from "@decko/base";
import type { LeadDaPlataforma } from "@decko/base";
import { Alert, Badge, Button, Card, CardBody, Modal, Page, PageHeader, Row } from "@decko/ui";

interface Props {
  onBack: () => void;
}

function motivo(cause: unknown, padrao: string): string {
  return cause instanceof Error && cause.message ? cause.message : padrao;
}

/* Os pedidos de contato que chegam pela página pública.
 *
 * A tela existe porque sem ela a landing é um buraco negro: o formulário grava o lead no
 * banco e não há onde olhar. Publicar captação sem leitura é perder contato sem nunca
 * saber que perdeu.
 *
 * Abre em **pendentes**, e não em "todos". A pergunta que se faz de manhã é "com quem eu
 * ainda não falei"; a lista inteira cresce para sempre e, cheia de gente já atendida,
 * esconde justamente quem está esperando.
 *
 * Detalhe e atendimento são modal, não outra tela: é o mesmo assunto, e separar obrigaria
 * a ir e voltar para responder uma pessoa.
 */
export function LeadsPage({ onBack }: Props) {
  const [pendentes, setPendentes] = useState(true);
  const [leads, setLeads] = useState<LeadDaPlataforma[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aberto, setAberto] = useState<LeadDaPlataforma | null>(null);
  const [observacao, setObservacao] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let vigente = true;
    setLeads(null);
    setErro(null);
    plataforma
      .leads(pendentes)
      .then((lista) => {
        if (vigente) setLeads(lista);
      })
      .catch((cause) => {
        if (!vigente) return;
        setLeads([]);
        setErro(motivo(cause, "Não foi possível carregar os pedidos de contato."));
      });
    return () => {
      vigente = false;
    };
  }, [pendentes]);

  async function marcar(lead: LeadDaPlataforma, atendido: boolean) {
    setBusy(true);
    try {
      await plataforma.marcarLead(lead.id, { atendido, observacao: observacao.trim() || null });
      setAberto(null);
      setLeads(null);
      setLeads(await plataforma.leads(pendentes));
    } catch (cause) {
      setErro(motivo(cause, "Não foi possível salvar."));
    } finally {
      setBusy(false);
    }
  }

  async function baixar() {
    setBusy(true);
    try {
      await plataforma.baixarLeadsCsv();
    } catch (cause) {
      setErro(motivo(cause, "Não foi possível baixar a planilha."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page>
      <PageHeader
        title="Pedidos de contato"
        description="Quem pediu para falar com um consultor pela página pública."
        onBack={onBack}
        action={
          <Button variant="secondary" inline onClick={baixar} disabled={busy}>
            Baixar planilha
          </Button>
        }
      />

      {erro && <Alert tone="danger">{erro}</Alert>}

      <div className="mb-4 flex gap-2">
        <Button
          variant={pendentes ? "primary" : "secondary"}
          inline
          onClick={() => setPendentes(true)}
        >
          A responder
        </Button>
        <Button
          variant={pendentes ? "secondary" : "primary"}
          inline
          onClick={() => setPendentes(false)}
        >
          Todos
        </Button>
      </div>

      <Card>
        {leads === null ? (
          <CardBody>
            <p className="text-base text-ink-muted">Carregando…</p>
          </CardBody>
        ) : leads.length === 0 ? (
          <CardBody>
            <p className="text-base text-ink-muted">
              {pendentes
                ? "Ninguém esperando resposta."
                : "Nenhum pedido de contato chegou ainda."}
            </p>
          </CardBody>
        ) : (
          <ul>
            {leads.map((lead) => (
              <Row key={lead.id}>
                <button
                  type="button"
                  onClick={() => {
                    setAberto(lead);
                    setObservacao(lead.observacao ?? "");
                  }}
                  className="min-w-0 flex-1 text-left"
                >
                  <span className="block truncate text-base font-medium text-ink">
                    {lead.nome}
                    {lead.empresa ? ` · ${lead.empresa}` : ""}
                  </span>
                  <span className="mt-0.5 block truncate text-sm text-ink-muted">
                    {lead.email}
                    {lead.segmento ? ` · ${lead.segmento}` : ""} · {dateTimeBr(lead.created_at)}
                  </span>
                </button>
                <span className="shrink-0">
                  {lead.atendido_em ? (
                    <Badge tone="success" icon="✓">
                      Atendido
                    </Badge>
                  ) : (
                    <Badge tone="warn" icon="!">
                      A responder
                    </Badge>
                  )}
                </span>
              </Row>
            ))}
          </ul>
        )}
      </Card>

      <Modal
        open={aberto !== null}
        title={aberto?.nome ?? ""}
        description={aberto?.empresa ?? undefined}
        onClose={() => setAberto(null)}
        bloqueado={busy}
        footer={
          aberto && (
            <>
              <Button variant="secondary" inline onClick={() => setAberto(null)} disabled={busy}>
                Fechar
              </Button>
              <Button
                inline
                loading={busy}
                onClick={() => marcar(aberto, aberto.atendido_em === null)}
              >
                {aberto.atendido_em === null ? "Marcar como atendido" : "Voltar para a responder"}
              </Button>
            </>
          )
        }
      >
        {aberto && (
          <div className="flex flex-col gap-4">
            <dl className="flex flex-col gap-2 text-base">
              <Linha rotulo="E-mail" valor={aberto.email} />
              <Linha rotulo="Telefone" valor={aberto.telefone} />
              <Linha rotulo="Segmento" valor={aberto.segmento} />
              <Linha rotulo="Veio de" valor={aberto.origem} />
              <Linha rotulo="Recebido em" valor={dateTimeBr(aberto.created_at)} />
              {/* A data do consentimento aparece porque é a prova que a LGPD pede, e prova
                  guardada e nunca mostrada não serve a quem precisa responder por ela. */}
              <Linha rotulo="Consentiu em" valor={dateTimeBr(aberto.consentimento_em)} />
            </dl>

            {aberto.mensagem && (
              <div>
                <p className="text-sm text-ink-muted">O que a pessoa escreveu</p>
                <p className="mt-1 whitespace-pre-wrap text-base text-ink">{aberto.mensagem}</p>
              </div>
            )}

            <label className="flex flex-col gap-1">
              <span className="text-sm text-ink-muted">O que ficou combinado</span>
              <textarea
                value={observacao}
                onChange={(evento) => setObservacao(evento.target.value)}
                rows={3}
                maxLength={2000}
                className="rounded-lg border border-line bg-surface px-3 py-2 text-base text-ink"
              />
            </label>
          </div>
        )}
      </Modal>
    </Page>
  );
}

function Linha({ rotulo, valor }: { rotulo: string; valor: string | null }) {
  if (!valor) return null;
  return (
    <div className="flex flex-wrap justify-between gap-2">
      <dt className="text-ink-muted">{rotulo}</dt>
      <dd className="text-ink">{valor}</dd>
    </div>
  );
}
