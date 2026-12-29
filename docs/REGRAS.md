# Regras da máquina de cortes

1. **Tipo de corte:** `assunto` (longo, 16:9, 2 a 15 min; padrão) ou `viral` (bem curto, 9:16, 20 a 59 s, nota de gancho, título na tela, legenda palavra por palavra). `ambos` faz os dois na mesma live.
2. **IA:** `normal` (nível EXECUTOR) ou `melhor` (nível SUPER), lidos do `~/.config/inema/modelos.env`, sempre pela assinatura. Nunca modelo fixo no código, nunca API.
3. **Saída:** os canais escolhidos (`escolhidos`); nenhum escolhido = canal da live. Cada corte sai em um canal só, nunca repetido em outro.
   - `por_assunto` não: reparte entre os escolhidos
   - `por_assunto` sim: o escolhido que mais combina; se nenhum combinar, espera o dono, para não cair em canal fora da escolha
4. **Quem publica é o x3.** A máquina corta, escolhe o canal e entrega; não publica.
5. **x4v** é o apelido desta máquina de cortes. Pasta, comando e serviços seguem com o nome antigo.

## Travas

- Com a entrega ligada, nada roda antes do clique do dono em **Liberar a máquina**. Nunca clicar por ele.
- Só um sistema corta por vez: no clique, o yt-pub-x3 para de cortar o canal; se a troca falhar, ele volta.
- O banco do yt-pub-x3 nunca é aberto daqui: só os comandos dele (`enviar-arquivo --corte`, `passar-cortes`, `registrar-live`, `situacao-cortes`).
- Corte entra na fila como corte: sai depois dos vídeos novos.
- IA só por assinatura; nenhum modelo fixo no código.
