import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
// De "vitest/config", e não de "vite": é a mesma função, com o bloco `test` tipado.
import { defineConfig } from "vitest/config";

/* O painel de quem vende o Decko. Separado do app do cliente por decisão registrada em
 * docs/adr/0028-painel-do-dono-em-app-proprio.md.
 *
 * **Sem PWA, de propósito.** O app do cliente guarda o pacote no aparelho porque o balcão
 * e a lavoura ficam sem rede, e tela que não abre lá é venda perdida. Este aqui é usado
 * por uma pessoa, numa mesa, com internet — guardar pacote só criaria a chance de ver
 * versão velha sem saber. */
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@decko/ui": fileURLToPath(new URL("../../packages/ui/src/index.ts", import.meta.url)),
      "@decko/base": fileURLToPath(new URL("../../packages/base/src/index.ts", import.meta.url)),
      /* Endereço escrito à mão pelo mesmo motivo que em apps/web: sem workspace npm na
       * raiz, código em packages/ não acha o React — o empacotador resolve import subindo
       * a partir da pasta do arquivo, e de packages/ ele sobe até a raiz do repositório
       * sem passar por node_modules nenhum. */
      react: fileURLToPath(new URL("./node_modules/react", import.meta.url)),
      "react-dom": fileURLToPath(new URL("./node_modules/react-dom", import.meta.url)),
    },
  },
  server: {
    // 5174 e não 5173: os dois sobem ao mesmo tempo durante o desenvolvimento.
    port: 5174,
    fs: { allow: ["./", "../../packages"] },
    proxy: {
      "/api": {
        target: process.env.DECKO_API_PROXY ?? "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    target: "es2020",
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/setupTests.ts"],
    env: { TZ: "America/Sao_Paulo" },
    restoreMocks: true,
    maxWorkers: "50%",
  },
});
