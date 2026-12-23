/* O formulário de contato da página pública.
 *
 * É o único JavaScript do site, e ele carrega com `defer`: a página inteira aparece e é
 * lida pelo buscador sem depender dele. Sem script, o formulário ainda mostra os campos —
 * o que ele perde é o envio, e aí o recado diz o que fazer.
 *
 * O destino é a API do próprio Decko: o lead cai no banco do dono do projeto, e não num
 * serviço de terceiro que ficaria com os dados de quem pediu contato.
 */

/* Endereco relativo, e nao `https://api.decko.app.br/...`: a chamada sai sob o dominio
 * da propria pagina e a Vercel a reescreve para a API (ver vercel.json). Com endereco
 * absoluto seria requisicao entre origens, e a API responde ao preflight com 400 e nenhum
 * `access-control-allow-origin` — `cors_origins` vem vazia de proposito. O formulario
 * falharia calado, que e o pior defeito possivel numa pagina cujo unico proposito e
 * receber contato. Mesmo arranjo que o sistema e o painel usam. */
const API = "/api/v1/core/leads";

const formulario = document.getElementById("formulario");
const recado = document.getElementById("recado");
const ano = document.getElementById("ano");

if (ano) ano.textContent = String(new Date().getFullYear());

/** De onde a pessoa veio, quando a campanha diz.
 *
 * É o que separa anúncio pago de boca a boca no fim do mês. Sem isto, o dono do projeto
 * paga por tráfego sem saber qual parte dele vira conversa. */
function origem() {
  const url = new URL(window.location.href);
  const campanha = url.searchParams.get("utm_source") || url.searchParams.get("origem");
  if (campanha) return campanha.slice(0, 200);
  if (document.referrer && !document.referrer.includes(window.location.host)) {
    try {
      return new URL(document.referrer).hostname.slice(0, 200);
    } catch {
      return null;
    }
  }
  return "direto";
}

function dizer(texto, tom) {
  if (!recado) return;
  recado.textContent = texto;
  recado.className = `recado recado--${tom}`;
}

formulario?.addEventListener("submit", async (evento) => {
  evento.preventDefault();

  const campos = new FormData(formulario);
  const botao = formulario.querySelector("button[type=submit]");

  if (!campos.get("consentimento")) {
    dizer("Para a gente entrar em contato, marque a caixinha de aceite.", "erro");
    return;
  }

  const corpo = {
    nome: String(campos.get("nome") || "").trim(),
    email: String(campos.get("email") || "").trim(),
    empresa: String(campos.get("empresa") || "").trim() || null,
    telefone: String(campos.get("telefone") || "").trim() || null,
    segmento: String(campos.get("segmento") || "").trim() || null,
    mensagem: String(campos.get("mensagem") || "").trim() || null,
    // O campo-armadilha vai como veio: quem o preencheu foi um robô, e o servidor
    // responde "obrigado" sem gravar nada.
    site: String(campos.get("site") || ""),
    origem: origem(),
    consentimento: true,
  };

  if (botao) botao.disabled = true;
  dizer("Enviando…", "neutro");

  try {
    const resposta = await fetch(API, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
    });

    if (!resposta.ok) {
      // O servidor recusou por regra — e-mail inválido, enxurrada do mesmo lugar. A
      // mensagem dele é melhor do que qualquer texto genérico daqui.
      const detalhe = await resposta
        .json()
        .then((corpo) => corpo?.detail)
        .catch(() => null);
      dizer(
        typeof detalhe === "string"
          ? detalhe
          : "Não consegui enviar agora. Tente de novo em instantes.",
        "erro",
      );
      return;
    }

    formulario.reset();
    dizer(
      "Recebido. A gente entra em contato pelo WhatsApp ou e-mail que você deixou.",
      "certo",
    );

    /* O evento sai **depois** do 201, e não no clique do botão: clique conta intenção,
     * e o que interessa saber é quantos pedidos chegaram de verdade. Medir o clique
     * faria a campanha parecer melhor do que foi toda vez que a API recusasse.
     *
     * `window.gtag` só existe se a pessoa aceitou a medição — ver o fim deste arquivo.
     * Nada do que ela digitou vai junto: só o ramo escolhido e de onde ela veio, que não
     * identificam ninguém. */
    window.gtag?.("event", "gerar_lead", {
      segmento: corpo.segmento || "nao-informado",
      origem: corpo.origem || "direto",
    });
  } catch {
    // Sem rede, ou API fora. Não existe recado honesto além deste.
    dizer(
      "Não consegui falar com o servidor. Confira sua conexão e tente de novo.",
      "erro",
    );
  } finally {
    if (botao) botao.disabled = false;
  }
});

/* Os modais dos ramos e dos módulos.
 *
 * `<dialog>` nativo: sem biblioteca, com tecla Esc e devolução de foco funcionando de
 * graça. O detalhe abre na mesma página porque ninguém quer pular de tela em tela para
 * descobrir se o sistema serve para o ramo dele. */
for (const gatilho of document.querySelectorAll("[data-abre]")) {
  gatilho.addEventListener("click", () => {
    document.getElementById(gatilho.dataset.abre)?.showModal();
  });
}

for (const dialogo of document.querySelectorAll("dialog")) {
  // Clique fora da caixa fecha: é o gesto que todo mundo tenta primeiro.
  dialogo.addEventListener("click", (evento) => {
    if (evento.target === dialogo) dialogo.close();
  });
  for (const fecha of dialogo.querySelectorAll("[data-fecha]")) {
    fecha.addEventListener("click", () => dialogo.close());
  }
}

/* ---------------------------------------------------------------------------
 * Medição de visitas, e o aviso que ela obriga.
 *
 * O Google Analytics grava cookie, e cookie de medição não é "estritamente
 * necessário": a ANPD e a LGPD pedem consentimento antes, não depois. Então nada é
 * carregado até a pessoa decidir — o `gtag` nem chega a ser baixado. É o oposto do
 * padrão do mercado, que grava primeiro e avisa com uma tarja depois.
 *
 * A escolha mora em `localStorage`, e não em cookie: guardar a recusa num cookie seria
 * gravar justamente o que a pessoa acabou de recusar.
 * ------------------------------------------------------------------------- */

const MEDICAO = "G-4GQD79JE6S";
const ESCOLHA = "decko-medicao";

/** A pessoa pediu para não ser rastreada no próprio navegador?
 *
 * Quem liga isso já respondeu a pergunta, e perguntar de novo numa tarja é fingir que
 * não ouviu. Nestes casos o aviso não aparece e o Analytics não carrega. */
function pediuParaNaoSeguir() {
  return (
    navigator.doNotTrack === "1" ||
    window.doNotTrack === "1" ||
    navigator.globalPrivacyControl === true
  );
}

function carregarMedicao() {
  if (document.getElementById("ga-tag")) return;

  const tag = document.createElement("script");
  tag.id = "ga-tag";
  tag.async = true;
  tag.src = `https://www.googletagmanager.com/gtag/js?id=${MEDICAO}`;
  document.head.appendChild(tag);

  window.dataLayer = window.dataLayer || [];
  // Precisa ser `arguments`, e não `(...args)`: o gtag lê o objeto `arguments` cru que
  // empilhamos, e uma lista comum chega como um argumento só, do tipo errado.
  window.gtag = function gtag() {
    // eslint-disable-next-line prefer-rest-params
    window.dataLayer.push(arguments);
  };
  /* `anonymize_ip` não existe mais no GA4 — ele já corta o IP sempre, e passar a opção
   * antiga só daria a falsa sensação de ter feito algo. O que dá para escolher é não
   * deixar o Google usar estes dados para anúncio.
   *
   * Vai por `set`, **antes** do `js` e do `config`, e não só dentro do `config`: medido em
   * 22/12/2026, dentro do `config` a primeira visita ainda saiu com `npa=0` na chamada
   * para o Google — ou seja, personalização de anúncio permitida. O `set` vale para tudo
   * que vier depois, e aí o `npa=1` aparece já na primeira. */
  window.gtag("set", "allow_google_signals", false);
  window.gtag("set", "allow_ad_personalization_signals", false);
  window.gtag("js", new Date());
  window.gtag("config", MEDICAO);
}

function guardarEscolha(valor) {
  try {
    localStorage.setItem(ESCOLHA, valor);
  } catch {
    // Navegação anônima com armazenamento bloqueado. A escolha vale para esta visita.
  }
}

function escolhaGuardada() {
  try {
    return localStorage.getItem(ESCOLHA);
  } catch {
    return null;
  }
}

function mostrarAviso() {
  const caixa = document.createElement("div");
  caixa.className = "aviso-medicao";
  caixa.setAttribute("role", "dialog");
  caixa.setAttribute("aria-label", "Aviso sobre medição de visitas");
  caixa.innerHTML = `
    <p>
      Este site pode medir visitas com o Google Analytics, para saber o que traz gente até
      aqui. Enquanto você não decidir, nada é gravado no seu aparelho.
      <a href="/privacidade#cookies">Como funciona</a>
    </p>
    <div class="aviso-medicao__botoes">
      <button type="button" data-medicao="sim" class="botao botao--pequeno">Aceitar</button>
      <button type="button" data-medicao="nao" class="botao botao--pequeno botao--vazado">
        Agora não
      </button>
    </div>`;

  for (const botao of caixa.querySelectorAll("[data-medicao]")) {
    botao.addEventListener("click", () => {
      const resposta = botao.dataset.medicao;
      guardarEscolha(resposta);
      if (resposta === "sim") carregarMedicao();
      caixa.remove();
      liberarRodape();
    });
  }

  document.body.appendChild(caixa);
  reservarEspaco(caixa);
}

/* O aviso flutua sobre a página, e sem isto ele **cobre o rodapé** — o texto legal, o e-mail
 * e os links ficam escondidos justamente enquanto a pessoa ainda não decidiu, que é quando
 * ela pode querer ler a política antes de aceitar. Esconder o caminho para a política atrás
 * do pedido de consentimento é o avesso do que a LGPD quer.
 *
 * A altura é medida, e não chutada, porque o aviso quebra em duas e em três linhas conforme a
 * largura da tela: número fixo sobraria no desktop e faltaria no celular. O `ResizeObserver`
 * mantém a medida certa quando a pessoa gira o aparelho. */
function reservarEspaco(caixa) {
  const medir = () => {
    const altura = caixa.offsetHeight;
    if (altura > 0) {
      document.body.style.setProperty("--espaco-do-aviso", `${altura + 32}px`);
      document.body.classList.add("tem-aviso-medicao");
    }
  };
  medir();
  if (typeof ResizeObserver === "function") {
    const observador = new ResizeObserver(medir);
    observador.observe(caixa);
    caixa.addEventListener("remover", () => observador.disconnect(), { once: true });
  }
}

function liberarRodape() {
  document.body.classList.remove("tem-aviso-medicao");
  document.body.style.removeProperty("--espaco-do-aviso");
}

if (!pediuParaNaoSeguir()) {
  const jaRespondeu = escolhaGuardada();
  if (jaRespondeu === "sim") carregarMedicao();
  else if (jaRespondeu !== "nao") mostrarAviso();
}

/* O botão da política, para a pessoa mudar de ideia. Retirar o consentimento tem que ser
 * tão fácil quanto dar — é o art. 8º, §5º da LGPD, e seria estranho a política falar
 * disso e não oferecer o caminho. */
document.getElementById("mudar-medicao")?.addEventListener("click", () => {
  guardarEscolha("nao");
  document.getElementById("ga-tag")?.remove();
  const recado = document.getElementById("recado-medicao");
  if (recado) {
    recado.textContent =
      "Pronto: a medição está desligada neste aparelho. Os cookies que o Google já tiver " +
      "gravado saem pela limpeza de dados do seu navegador.";
  }
});
