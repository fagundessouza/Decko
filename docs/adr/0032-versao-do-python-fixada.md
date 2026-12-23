# ADR 0032 — A versão do Python é fixada, e a mesma em todo lugar

- **Data:** 2026-12-23
- **Status:** aceito
- **Mexe em:** `.python-version`, `requires-python` dos onze pacotes, `.github/workflows/ci.yml`

## Contexto

Até 23/12/2026 nada no repositório dizia em que versão do Python o Decko roda. O
`requires-python` dizia `>=3.13`, que aceita qualquer coisa, e o CI usava
`astral-sh/setup-uv` sem fixar versão — então cada máquina pegava a que encontrasse, e a
escolha mudava com a data de instalação.

O resultado medido naquele dia:

| Onde | Versão |
|---|---|
| Desenvolvimento | 3.13.15 |
| Esteira | 3.13 |
| **Servidor de produção** | **3.15.3** |

**A esteira não provava o que roda em produção.** E não é hipótese: ela já deixou passar um
defeito real.

A chave de criptografia de documento (ADR 0031) é gerada pelos instaladores com
`openssl rand -base64 32`, que produz o alfabeto **padrão** do base64 — com `+` e `/`. O
código a decodificava com `base64.urlsafe_b64decode`. No 3.13 isso funciona e não avisa nada.
No 3.15 o Python avisa que vai passar a **descartar** esses caracteres, o que derivaria uma
chave diferente em silêncio e tornaria **ilegível todo documento gravado** — com o sintoma
aparecendo meses depois, longe da causa.

Os 1107 testes passavam verdes. O defeito só apareceu porque a cifra foi provada rodando no
servidor. Pior: o teste escrito para cobri-lo **não falhava** quando o defeito era devolvido
ao lugar, porque no 3.13 não havia o que detectar — confirmado por teste de mutação.

## Decisão

**1. A versão fica num `.python-version` na raiz, e é a minor que o servidor roda.**

Hoje, `3.15`. É a única fonte: `uv` a lê no desenvolvimento, e o CI a lê pelo
`python-version-file`. Número escrito à mão no workflow seria uma segunda fonte, que sai de
sincronia.

Fixa-se a **minor**, não o patch. É a minor que carrega mudança de comportamento da
biblioteca padrão; exigir patch idêntico quebraria a cada atualização de segurança do
servidor sem proteger de nada. Na prática desenvolvimento e esteira ficam no 3.15.0 e o
servidor no 3.15.3, e isso é aceito.

**2. O `requires-python` dos onze pacotes sobe para `>=3.15`.**

Não é enfeite: é o que faz a resolução de dependência acontecer para a versão que vai rodar.
A re-resolução tirou 611 linhas de rodas de 3.13 e 3.14 da `uv.lock` e **não mudou nenhuma
versão de dependência** — prova de que a trava era mesmo só sobre o Python.

**3. Subir a versão é mudança deliberada, com a suíte rodada antes.**

Não é para acontecer por acaso de qual máquina compilou. Quem subir confere que a suíte passa
e que nenhum aviso novo apareceu.

## Consequências

- **O teste do base64 ganhou dentes.** O mesmo teste de mutação que falhava em pegar o
  defeito agora o pega. Era o objetivo.
- **Dependência sem roda pronta trava.** Aconteceu na hora: `pyyaml` 6.0.3 não tem roda para
  3.15 no Windows, e o `uv` tentou compilar — o que exige o compilador da Microsoft, que não
  está instalado. Resolveu-se subindo para a 6.0.5, que tem. **Este é o custo real de estar na
  versão nova**, e vai voltar a acontecer: ao subir de minor, esperar que algum pacote ainda
  não tenha roda e precise de atualização junto.
- **A esteira ficou mais lenta para começar**, porque o `uv` baixa a versão em vez de usar a
  que a imagem já tem. É segundos, e paga-se de bom grado.
- **O desenvolvimento em Windows depende de roda pronta.** Quem não tiver o compilador da
  Microsoft fica preso ao que tem roda. É limitação de máquina, não do projeto, mas é bom
  saber antes de subir de minor numa sexta-feira.

## O que foi recusado

**Deixar `>=3.13` e fixar só o `.python-version`.** Seria menos mexida, e a lock continuaria
resolvendo para as duas versões. Recusado porque a lock resolvida para 3.13 pode escolher
pacote mais antigo por compatibilidade com uma versão que ninguém roda — exatamente o oposto
de provar o que vai para produção.

**Baixar o servidor para 3.13.** Seria alinhar para trás, e o 3.15 não tinha problema nenhum:
quem estava errado era o código do base64. Alinhar para trás também adiaria o encontro com
avisos que um dia viriam de qualquer jeito.

**Fixar o patch exato (`3.15.3`).** Quebraria a cada atualização de segurança do servidor, e
não há diferença de comportamento entre patches que justifique o incômodo.
