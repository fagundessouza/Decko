import { lazy, Suspense, useCallback, useEffect, useState } from "react";

import { ApiError, login, logout, restoreSession, type SessionInfo } from "@decko/base";
import { Alert, Button, Card, TextField } from "@decko/ui";

import { Shell, type View } from "./components/Shell";

const LeadsPage = lazy(() =>
  import("./pages/LeadsPage").then((m) => ({ default: m.LeadsPage })),
);
const MeusClientesPage = lazy(() =>
  import("./pages/MeusClientesPage").then((m) => ({ default: m.MeusClientesPage })),
);
const AssinaturasPage = lazy(() =>
  import("./pages/AssinaturasPage").then((m) => ({ default: m.AssinaturasPage })),
);



/* O painel de quem vende o Decko.
 *
 * Decisão e motivos: docs/adr/0028-painel-do-dono-em-app-proprio.md. O que este arquivo
 * precisa deixar claro é o que ele **não** faz: não escolhe módulo, não troca de empresa,
 * não tem operador nem PIN. Nada disso é do dono da plataforma, e trazer a navegação do
 * app do cliente para cá seria repetir a mistura que esta separação desfez.
 */
export default function App() {
  const [info, setInfo] = useState<SessionInfo | null>(null);
  const [carregando, setCarregando] = useState(true);

  useEffect(() => {
    restoreSession()
      .then((retomada) => setInfo(retomada && retomada.is_platform_admin ? retomada : null))
      .catch(() => setInfo(null))
      .finally(() => setCarregando(false));
  }, []);

  const sair = useCallback(async () => {
    await logout().catch(() => undefined);
    setInfo(null);
  }, []);

  if (carregando) return null;
  if (!info) return <Entrada onEntrou={setInfo} />;

  return (
    <Shell nome={info.user.full_name} onSair={sair}>
      {(view: View, irPara) => (
        <Suspense fallback={null}>
          {view === "leads" && <LeadsPage onBack={() => irPara("home")} />}
          {view === "meusClientes" && <MeusClientesPage onBack={() => irPara("home")} />}
          {view === "assinaturas" && <AssinaturasPage onBack={() => irPara("home")} />}
        </Suspense>
      )}
    </Shell>
  );
}

function Entrada({ onEntrou }: { onEntrou: (info: SessionInfo) => void }) {
  const [empresa, setEmpresa] = useState("decko");
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [entrando, setEntrando] = useState(false);

  async function entrar(evento: React.FormEvent) {
    evento.preventDefault();
    setErro(null);
    setEntrando(true);
    try {
      const entrou = await login({ tenantSlug: empresa, email, password: senha });
      if (!entrou.is_platform_admin) {
        /* Dizer o motivo, e não devolver uma tela vazia. Quem tem conta no Decko e digita
         * o endereço do painel por engano precisa entender que errou de lugar — tela
         * vazia é o sintoma que faz a pessoa achar que o sistema quebrou.
         *
         * Dizer aqui não vaza nada: a pessoa já provou quem é ao entrar. Quem **não**
         * provou recebe 404 do servidor em cada rota da plataforma, que é o que esconde
         * a existência da área — ver docs/adr/0021-nivel-de-plataforma.md. */
        await logout().catch(() => undefined);
        setErro("Esta conta não administra a plataforma. O sistema fica em decko.app.br.");
        return;
      }
      onEntrou(entrou);
    } catch (causa) {
      setErro(
        causa instanceof ApiError && causa.message
          ? causa.message
          : "Não foi possível entrar. Confira os dados e tente de novo.",
      );
    } finally {
      setEntrando(false);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-bg px-5 py-10">
      <div className="w-full max-w-sm">
        <h1 className="mb-1 text-2xl font-bold tracking-tight text-ink">Decko — plataforma</h1>
        <p className="mb-7 text-base text-ink-muted">Quem administra o Decko entra por aqui.</p>
        <Card>
          <form onSubmit={entrar} className="flex flex-col gap-4 p-5">
            {erro && <Alert tone="danger">{erro}</Alert>}
            <TextField
              label="Código da empresa"
              value={empresa}
              onChange={(evento) => setEmpresa(evento.target.value)}
              autoComplete="organization"
            />
            <TextField
              label="E-mail"
              type="email"
              value={email}
              onChange={(evento) => setEmail(evento.target.value)}
              autoComplete="username"
            />
            <TextField
              label="Senha"
              type="password"
              value={senha}
              onChange={(evento) => setSenha(evento.target.value)}
              autoComplete="current-password"
            />
            <Button type="submit" disabled={entrando || !empresa || !email || !senha}>
              {entrando ? "Entrando…" : "Entrar"}
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
