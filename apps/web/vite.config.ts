import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
// De "vitest/config", e não de "vite": é a mesma função, com o bloco `test` tipado.
import { defineConfig } from "vitest/config";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    /* O pacote inteiro fica guardado no aparelho.
     *
     * Sem isto, internet caída não deixava nem abrir: o navegador mostrava a própria tela
     * de erro, e para quem está no balcão ou na lavoura isso é indistinguível de "o Decko
     * morreu". Guardar o pacote é a metade barata do offline-first da
     * docs/adr/0019-offline-first.md — a tela abre; o que ela deixa **fazer** sem rede é a
     * outra metade, que continua bloqueada pelas perguntas em aberto daquela ADR.
     */
    VitePWA({
      /* "prompt", e não "autoUpdate": o alvo inclui PDV, e atualização que recarrega
       * sozinha pode cair no meio de uma venda. Quem escolhe a hora é quem está operando. */
      registerType: "prompt",
      /* `icons.svg` saiu daqui em 22/12/2026 junto com o arquivo: os icones de modulo
       * viraram SVG dentro do pacote, e apontar para um arquivo que nao existe mais e
       * configuracao morta esperando confundir quem ler depois. */
      includeAssets: ["favicon.svg"],
      manifest: {
        name: "Decko",
        short_name: "Decko",
        description: "Gestão e frente de caixa",
        lang: "pt-BR",
        start_url: "/",
        display: "standalone",
        background_color: "#1e2a38",
        theme_color: "#1e2a38",
        icons: [
          // O ícone definitivo é trabalho de marca, não de build — ver docs/BRAND.md.
          { src: "favicon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" },
        ],
      },
      workbox: {
        globPatterns: ["**/*.{js,css,html,svg,png,woff2}"],
        /* O `og.png` fica de fora, e e por isso que esta linha existe: sao 193 KB que so
         * o robo do WhatsApp busca, uma vez, ao desdobrar o link. Guardado no aparelho
         * ele seria 193 KB baixados e ocupados em todo celular fraco e todo PC de caixa
         * para uma imagem que ninguem ali ve. Leveza e requisito, nao detalhe. */
        globIgnores: ["**/og.png"],
        /* Qualquer caminho abre o index guardado: a navegação é por estado, e sem isto
         * recarregar a página fora da raiz falharia justamente quando não há rede. */
        navigateFallback: "index.html",
        // A API nunca sai do cache. Saldo e cadastro vêm do servidor ou não vêm — guardar
        // resposta aqui seria mostrar número velho com cara de atual.
        navigateFallbackDenylist: [/^\/api\//],
        cleanupOutdatedCaches: true,
      },
      devOptions: {
        // Desligado em desenvolvimento: service worker guardando pacote enquanto se edita
        // código é a origem clássica de "mas eu já corrigi isso".
        enabled: false,
      },
    }),
  ],
  resolve: {
    /* O kit base vive em packages/ui, fora da raiz deste app, porque agora tem dois
     * consumidores — ver docs/adr/0028-painel-do-dono-em-app-proprio.md. Por apelido e
     * nao por caminho relativo: o relativo muda com a profundidade da pasta de quem
     * importa, e o mesmo botao apareceria com tres grafias diferentes no projeto. */
    alias: {
      "@decko/ui": fileURLToPath(new URL("../../packages/ui/src/index.ts", import.meta.url)),
      "@decko/base/local": fileURLToPath(
        new URL("../../packages/base/src/local.ts", import.meta.url),
      ),
      "@decko/base": fileURLToPath(
        new URL("../../packages/base/src/index.ts", import.meta.url),
      ),
      /* O React tambem precisa de endereco escrito, e pela mesma razao que o TypeScript
       * precisa no tsconfig: o empacotador resolve import subindo a partir da pasta do
       * **arquivo**, e de packages/ui ele sobe ate a raiz do repositorio sem passar por
       * apps/web/node_modules, que e onde o React esta.
       *
       * Isto e remendo, e a peca que falta e um workspace npm na raiz — com ele, o
       * node_modules sobe para a raiz e os tres apelidos daqui e do tsconfig somem de
       * uma vez. Nao foi feito junto de proposito: mexe no `npm ci` da esteira e na
       * montagem da Vercel, que acabou de ser consertada, e isso merece mudanca propria. */
      react: fileURLToPath(new URL("./node_modules/react", import.meta.url)),
      "react-dom": fileURLToPath(new URL("./node_modules/react-dom", import.meta.url)),
    },
  },
  server: {
    port: 5173,
    /* A guarda de arquivos do Vite recusa servir de fora da raiz do app, e o kit base
     * esta fora dela. Listar aqui substitui o padrao, entao a raiz precisa vir junto. */
    fs: { allow: ["./", "../../packages"] },
    proxy: {
      // Evita CORS em desenvolvimento e mantém o front chamando caminhos relativos,
      // que é como ele roda em produção atrás de um único domínio.
      "/api": {
        // 8000 é o padrão do `.claude/launch.json`. `DECKO_API_PROXY` existe para quando
        // a porta já está ocupada por outra instância — acontece com a API deixada de pé
        // de uma sessão anterior, e aí o front conversa com o servidor errado sem avisar.
        target: process.env.DECKO_API_PROXY ?? "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    // O alvo inclui máquina de caixa antiga; sem isso o bundle não roda em navegador
    // desatualizado e a falha aparece só no cliente.
    target: "es2020",
  },
  test: {
    // jsdom e não o navegador: o que estes testes afirmam é sobre foco e marcação, que
    // o jsdom representa fielmente. Navegador de verdade custa minutos na esteira e se
    // paga quando houver afirmação sobre pintura — hoje não há.
    environment: "jsdom",
    /* So `src`. O teste de sessao guardada ficou aqui de proposito, mesmo com o codigo
     * que ele exercita morando em packages/base: ele usa a fila de envio, que e do app do
     * cliente e so dele. Teste em packages/ volta a fazer sentido quando houver um que
     * nao dependa de nada daqui. */
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/setupTests.ts"],
    /* O produto é brasileiro e as datas são lidas por quem está no Brasil. Sem fixar o
     * fuso, o teste que guarda a data local passaria por engano na esteira, que roda em
     * UTC: lá o dia local e o dia UTC coincidem, e o defeito que ele vigia desaparece. */
    env: { TZ: "America/Sao_Paulo" },
    restoreMocks: true,
    /* Metade dos núcleos, e não todos.
     *
     * Cada arquivo monta o seu próprio jsdom, e vários montam a aplicação inteira. Com um
     * trabalhador por núcleo, a máquina satura e testes que passam sozinhos em menos de
     * dois segundos estouram esperas de cinco — intermitência que não diz nada sobre o
     * produto e custa a confiança no conjunto. Serializar resolveria e seria lento demais;
     * metade dos núcleos manteve a suíte estável sem mudar o tempo de parede de forma
     * perceptível. */
    maxWorkers: "50%",
  },
});
