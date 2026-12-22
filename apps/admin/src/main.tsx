import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { theme } from "@decko/base";

import App from "./App";
import "./styles.css";

/* Sem `registerSW`: este app não guarda pacote no aparelho — o porquê está no
 * vite.config.ts. E sem `recibo.aplicar()`: daqui não se imprime cupom. */

// Antes do primeiro render, senão o modo escuro pisca branco a cada abertura.
theme.apply(theme.get());

const container = document.getElementById("root");
if (!container) throw new Error("elemento #root não encontrado em index.html");

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
