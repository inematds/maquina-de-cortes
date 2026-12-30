# x4v: Máquina de Cortes

[![Máquina de Cortes: a sua live vira cortes prontos](guia/assets/banner.jpg)](https://inematds.github.io/x4v-maquina-de-cortes/guia/)

**🇧🇷 [Português](README.md) · 🇺🇸 [English](README.en.md) · 🇪🇸 [Español](README.es.md)**

## O que é

A Máquina de Cortes (apelido: x4v) é um kit grátis para quem faz live no YouTube e quer aproveitar a live inteira. Ela acha os melhores trechos, monta cada um como um vídeo próprio e mostra tudo num painel no seu computador. Você descarta o que não gostou, escolhe os canais que recebem e só então ela começa a entregar. Cada corte sai em um canal só, sem repetir o vídeo. Precisa de um computador com Linux e de uma assinatura do Claude ou do ChatGPT. Quem publica no YouTube é outro kit gratuito, o [yt-pub-x3](https://github.com/inematds/yt-pub-x3).

## 📖 Guia de uso

Guia completo, sem nada técnico: **https://inematds.github.io/x4v-maquina-de-cortes/guia/**

## Peça para a sua IA

Abra o Claude Code ou o Codex numa pasta sua e cole:

```text
Leia o repositório https://github.com/inematds/x4v-maquina-de-cortes (o README explica tudo, inclusive a instalação). Me explique em linguagem simples o que ele faz e o que não faz. Confira se o meu computador tem o que ele pede e me diga o que falta. Não instale nem mude nada antes do meu sim. Com o meu sim: baixe o kit e os dois projetos que ele usa, crie a ficha do meu canal comigo e rode os testes. Depois corte uma live minha só para eu ver, com a entrega desligada, e abra o painel. Nunca clique em Liberar a máquina por mim.
```

## O que ela não faz

- Não publica: entrega para a fila do yt-pub-x3, que publica nos horários dele.
- Não prevê audiência: a nota do viral compara os trechos da mesma live.
- Não entrega nada antes do seu clique em **Liberar a máquina**.

## Quanto custa

O guia e o kit são grátis. Você precisa já ter uma assinatura do Claude ou do ChatGPT e um computador com Linux: confira o preço das assinaturas no site oficial de cada uma. A máquina não usa serviço cobrado por uso.

- **🧠 IA por assinatura:** lê a fala da live, escolhe os trechos e, se você quiser, o canal. Gasta o limite do seu plano.
- **⚙️ Programa na sua máquina:** baixa, transcreve, corta, monta e confere. Não gasta IA.

## O que vem no kit

Este kit serve para você transformar cada live em cortes prontos, escolhendo o que sai e em qual canal. Para isso, você recebe:

**As peças principais**

- **[Painel no seu computador](painel/index.html)**: números, a lista de cortes por live com links e o que já foi publicado, os vídeos, e os botões de escolher, descartar e liberar.
- **[Corte por assunto](lib/assunto.py)**: separa a live por tema, em vídeos de 2 a 15 minutos.
- **[Corte viral](lib/viral.py)**: acha os trechos que prendem e monta em pé, com manchete grande e legenda. A [montagem](montagem/) veio do [podcast-em-shorts](https://github.com/inematds/podcast-em-shorts) (MIT); fontes Anton e Montserrat (OFL).
- **[Escolha do canal](lib/regra.py)**: manda cada corte para um só dos canais que você marcou.
- **[Rodada da madrugada](systemd/x4v@.timer)**: procura live nova, corta e entrega aos poucos, depois do seu sim.

**O que vem junto**

- **[Ficha de exemplo](maquinas/_exemplo.yaml)**: o modelo comentado para o canal da live, os canais que recebem e os limites.
- **[Pedidos prontos da IA](prompts/)**: ensinam a escolher trecho e canal; dá para adaptar.
- **[Lista de nomes](marca/trocas.json)**: corrige os nomes que a transcrição costuma errar.
- **[Testes](tests/test_cortes.py)**: 67 conferências, sem usar IA nem publicar nada.

---

## Instalação técnica

Precisa de Linux, Python 3 com `pyyaml`, `opencv` e `pillow`, `ffmpeg`, `yt-dlp`, uma assinatura (Claude ou Codex) e dois projetos ao lado, em `~/projetos/`: [inemavox](https://github.com/inematds/inemavox) (transcrição) e [yt-pub-x3](https://github.com/inematds/yt-pub-x3) 0.25.12 ou mais novo (fila e publicação).

```bash
git clone https://github.com/inematds/x4v-maquina-de-cortes ~/projetos/x4v-maquina-de-cortes && cd ~/projetos/x4v-maquina-de-cortes
cp maquinas/_exemplo.yaml maquinas/minhalive.yaml   # canal da live, pasta e canais que podem receber
./cortes.py cortar minhalive CODIGO_DO_VIDEO --tipo viral --ia melhor   # com "entregar: false": só para ver
./cortes.py painel                                  # http://localhost:8241
```

Gostou do que viu? Ponha `entregar: true` na ficha, instale o painel e o timer, e clique em **Liberar a máquina**:

```bash
cp systemd/x4v* ~/.config/systemd/user/ && systemctl --user daemon-reload
systemctl --user enable --now x4v-painel.service x4v@minhalive.timer
```

**Modelos de IA.** Cada etapa usa um nível do arquivo `~/.config/inema/modelos.env`. Crie-o com os modelos da sua assinatura:

```bash
INEMA_CODEX_EXECUTOR=<modelo do dia a dia>
INEMA_CODEX_MENOR=<modelo mais leve>
INEMA_CLAUDE_SUPER=<modelo mais forte>
```

Tem só uma das assinaturas? Troque o `motor` das etapas em `lib/ia.yaml` (`codex` ou `claude`) e preencha as variáveis desse motor. `./cortes.py ia` mostra o que está valendo.

## Para onde vai cada corte

Você escolhe os canais que recebem. **Cada corte sai em um canal só: o mesmo vídeo nunca se repete em outro.**

| Canais escolhidos | O assunto decide? | O corte sai em |
|---|---|---|
| nenhum | tanto faz | canal da própria live |
| um | Não | nesse canal |
| vários | Não | repartido entre eles, um canal para cada corte |
| um ou vários | Sim | o escolhido que mais combina; se nenhum combinar, o corte espera você |

O canal da live também está na lista. Se você escolher outros canais e quiser que ele continue recebendo, escolha-o também. Trocar os canais vale para o que ainda não saiu; o que já saiu não é enviado de novo.

## Onde configurar

São dois lugares: a ficha da máquina manda no corte; a ficha do canal no yt-pub-x3 manda na publicação.

**Ficha da máquina:** `maquinas/<nome>.yaml`, uma por canal de origem. O modelo comentado é `maquinas/_exemplo.yaml`.

| O que | Campo | Muda no painel? |
|---|---|---|
| Canal de origem (nome no publicador) | `entrada.canal` | não |
| Canal do YouTube de onde vêm as lives | `entrada.youtube_id` | não |
| Pasta das lives baixadas e dos cortes | `entrada.pasta` | não |
| Tipo de corte e força da IA | `corte.tipo`, `corte.ia` | sim |
| Virais por live e nota mínima | `corte.virais_por_live`, `corte.nota_minima` | não |
| Canais que recebem | `saida.escolhidos` | sim |
| O assunto decide o canal | `saida.por_assunto` | sim |
| Lista de canais que podem ser escolhidos e o público de cada um | `saida.canais` | não |
| Cortes entregues por dia em cada canal | `saida.max_por_canal_dia` | não |
| Lives cortadas por dia | `max_por_dia` | não |
| Entrega ligada | `entregar` | não; o painel só tem o botão Liberar |

A ficha é lida a cada rodada: não precisa reiniciar nada. O que foi escolhido no painel vence a ficha.

**Outro canal de origem:** copie o exemplo para `maquinas/<nome>.yaml`, rode `./cortes.py comecar <nome>` e ligue o timer com `systemctl --user enable --now x4v@<nome>.timer`.

**Horário da rodada:** `systemd/x4v@.timer`, copiado para `~/.config/systemd/user/`. Depois de mudar, rode `systemctl --user daemon-reload` e reinicie o timer.

**Horários de publicação, redes e capas:** `canais/<canal>.yaml` do yt-pub-x3. Os horários também mudam no painel dele, na porta 8090.

**Onde fica cada coisa**

| O que | Caminho |
|---|---|
| Cortes esperando a entrega | `dados/cortes.db` (`CORTES_DB` muda) |
| Lives, transcrições e cortes prontos | a pasta de `entrada.pasta`. Pode ser um atalho para outro disco: `ln -s /outro-disco/lives dados/lives`. Com o disco fora do ar, a rodada dá erro em vez de encher o disco principal |
| Fichas e escolhas do painel | `maquinas/` (`CORTES_MAQUINAS` muda) |
| Fila de publicação | `data/x3.db`, no yt-pub-x3 |
| Vídeos já na fila de publicação | `data/acervo/`, no yt-pub-x3 |
| Pasta do yt-pub-x3 | `~/projetos/yt-pub-x3` (`CORTES_X3` muda) |

As filas são bancos de dados: veja e mude pelos painéis, não direto no arquivo.

## O processo, do início ao fim

🧠 você · ⚙️ script ou timer · 🤖 IA da assinatura

| # | Passo | Comando | Quem |
|---|---|---|---|
| 1 | Escolher o tipo de corte, a IA e a regra de canal | painel ou `maquinas/<nome>.yaml` | 🧠 |
| 2 | Achar lives novas do canal de entrada | `cortes.py sincronizar <nome>` | ⚙️ |
| 3 | Transcrever: legenda do YouTube ou Whisper local | dentro de `cortar` | ⚙️ |
| 4 | Escolher os trechos, por assunto ou pelo gancho | `prompts/assunto.txt` · `prompts/viral.txt` | 🤖 |
| 5 | Conferir tamanho, sobreposição e nota mínima | dentro de `cortar` | ⚙️ |
| 6 | Baixar a live e cortar | `cortes.py cortar <nome> <live>` | ⚙️ |
| 7 | Só no viral: tempo de cada palavra, montagem 9:16 e checagem de imagem, som e texto | [`montagem/`](montagem/) | ⚙️ |
| 8 | Dizer em que canais cada corte combina | `prompts/canal.txt` | 🤖 |
| 9 | Ver os números, os cortes e para onde iriam | `cortes.py painel` · `cortes.py plano <nome>` | 🧠 |
| 10 | Olhar os cortes, descartar o que não serve e soltar a máquina | botão **Liberar a máquina** no painel | 🧠 |
| 11 | Entregar ao yt-pub-x3, do melhor para o pior, com limite por canal e por dia | `cortes.py entregar <nome>`, só com `entregar: true` e depois de liberar | ⚙️ |
| — | A rodada completa, de madrugada | `cortes.py rodar <nome>` (`systemd/`, 01:35 e 03:35) | ⚙️ |

## Travas

- **A entrega nasce desligada** (`entregar: false`) e o painel não a liga: só mudando a ficha.
- **Ligada, ela ainda espera você olhar o painel.** A rodada agendada não corta nem entrega até o clique em **Liberar a máquina**, que aparece com `entregar: true`. Com `entregar: false`, só o ensaio à mão (`cortes.py cortar`) funciona. Abrir a página não libera. O clique passa o corte do x3 para cá de uma vez; se algo falhar, o x3 volta a cortar e a máquina segue parada. Para parar de novo: apagar `maquinas/<nome>.liberada.json` e rodar `yt-pub-x3 passar-cortes <canal> --voltar`.
- **Desligou o corte do x3 antes de liberar?** As lives que saírem nesse meio-tempo entram na fila no clique; as antigas ficam de fora.
- **O ensaio não sai repetido:** ao liberar, corte por assunto de live que o x3 já cortou fica de fora.
- **Só um sistema corta por vez.** A máquina recusa a entrega enquanto o corte do x3 estiver ligado no canal da origem.
- **O painel não reescreve a ficha:** a escolha feita nele fica em `maquinas/<nome>.painel.json` e vence o tipo, a IA e as chaves da ficha.
- **Corte sem canal escolhido espera.** Se a IA falhar ao escolher pelo assunto, ele não cai na origem por engano.
- **O x3 precisa aceitar corte** (`enviar-arquivo --corte`). Sem isso, a máquina recusa a entrega em vez de furar a fila dos vídeos novos.
- **Corte viral reprovado na checagem não sai**; fica no painel com o motivo.
- **IA só pela assinatura.** Não existe código de API. O modelo é um nível do `~/.config/inema/modelos.env` (`cortes.py ia` mostra qual está valendo).
- O banco do x3 nunca é aberto daqui. Cada live cortada é avisada pelo comando dele (`registrar-live`), que recebe a transcrição para dar título, descrição e capa à live.

## Capas

A máquina não faz capa. Quem faz é o yt-pub-x3, logo depois que o corte é publicado:

- **Por assunto (16:9):** a capa nasce do título e da descrição do corte, no gerador escolhido no painel de modelos (`INEMA_IMAGEM_MOTOR__X3`). Com a Agnes, a IA de textos escolhe um gancho de 2 a 4 palavras e uma cena, a arte sai sem texto e o gancho é escrito por código. Com o Codex, o texto já vem na arte.
- **Viral (9:16):** não leva capa. A manchete já está na tela do vídeo.
- **Se a capa falhar,** o vídeo fica no ar sem ela e o x3 tenta de novo na troca diária de capas.

## Arquivos

- `cortes.py`: comandos · `lib/liberacao.py`: a trava do painel · `lib/regra.py`: para onde vai · `lib/assunto.py` e `lib/viral.py`: os dois tipos
- `lib/ia.yaml`: qual nível de IA cada etapa usa · `marca/trocas.json`: nomes que a transcrição erra
- `docs/REGRAS.md`: as regras de corte, de canal e as travas

Testes: `python3 -m unittest tests.test_cortes` (sem IA, rede, GPU nem publicação).

## Versão

0.5.5.
