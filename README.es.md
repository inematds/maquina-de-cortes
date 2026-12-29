# Máquina de Cortes

[![Máquina de Cortes: tu directo se convierte en clips listos](guia/assets/banner-es.jpg)](https://inematds.github.io/maquina-de-cortes/guia/es/)

**🇧🇷 [Português](README.md) · 🇺🇸 [English](README.en.md) · 🇪🇸 [Español](README.es.md)**

## Qué es

La Máquina de Cortes (apodo: x4v) es un kit gratuito para quien hace directos en YouTube y quiere aprovechar el directo entero. Encuentra los mejores fragmentos, monta cada uno como un vídeo propio y lo muestra todo en un panel en tu ordenador. Tú descartas lo que no te haya gustado, eliges los canales que reciben y solo entonces empieza a entregar. Cada clip sale en un solo canal, sin repetir el vídeo. Necesitas un ordenador con Linux y una suscripción a Claude o a ChatGPT. Quien publica en YouTube es otro kit gratuito, [yt-pub-x3](https://github.com/inematds/yt-pub-x3/blob/main/README.es.md).

## 📖 Guía de uso

Guía completa, sin nada técnico: **https://inematds.github.io/maquina-de-cortes/guia/es/**

## Pídeselo a tu IA

Abre Claude Code o Codex en una carpeta tuya y pega:

```text
Lee el repositorio https://github.com/inematds/maquina-de-cortes (el README lo explica todo, incluida la instalación). Explícame en lenguaje sencillo qué hace y qué no hace. Comprueba si mi ordenador tiene lo que pide y dime qué falta. No instales ni cambies nada antes de que te diga que sí. Cuando te diga que sí: descarga el kit y los tres proyectos que usa, crea conmigo la ficha de mi canal y ejecuta las pruebas. Después corta un directo mío solo para que yo lo vea, con la entrega desactivada, y abre el panel. Nunca hagas clic en Liberar a máquina (Poner en marcha la máquina) por mí.
```

## Lo que no hace

- No publica: entrega a la cola de yt-pub-x3, que publica en sus propios horarios.
- No predice audiencia: la puntuación del viral compara los fragmentos del mismo directo.
- No entrega nada antes de que hagas clic en **Liberar a máquina** (Poner en marcha la máquina).

## Cuánto cuesta

La guía y el kit son gratuitos. Necesitas tener ya una suscripción a Claude o a ChatGPT y un ordenador con Linux: consulta el precio de las suscripciones en el sitio oficial de cada una. La máquina no usa ningún servicio de pago por uso.

- **🧠 IA por suscripción:** lee lo que se dice en el directo, elige los fragmentos y, si quieres, el canal. Consume el límite de tu plan.
- **⚙️ Programa en tu máquina:** descarga, transcribe, corta, monta y revisa. No consume IA.

## Qué incluye el kit

Este kit sirve para que conviertas cada directo en clips listos, eligiendo qué sale y en qué canal. Para ello, recibes:

**Las piezas principales**

- **[Panel en tu ordenador](painel/index.html)**: números, la lista de cortes por directo con enlaces y lo que ya se ha publicado, los vídeos, y los botones para elegir, descartar y liberar.
- **[Corte por tema](lib/assunto.py)**: separa el directo por temas, en vídeos de 2 a 15 minutos.
- **[Corte viral](lib/viral.py)**: encuentra los fragmentos que enganchan y los monta en vertical, con titular y subtítulos.
- **[Elección del canal](lib/regra.py)**: envía cada clip a uno solo de los canales que has marcado.
- **[Ronda de madrugada](systemd/maquina-de-cortes@.timer)**: busca directos nuevos, corta y entrega poco a poco, después de tu visto bueno.

**Lo que viene incluido**

- **[Ficha de ejemplo](maquinas/_exemplo.yaml)**: el modelo comentado para el canal del directo, los canales que reciben y los límites.
- **[Instrucciones listas para la IA](prompts/)**: le enseñan a elegir fragmento y canal; se pueden adaptar.
- **[Lista de nombres](marca/trocas.json)**: corrige los nombres en los que la transcripción suele equivocarse.
- **[Pruebas](tests/test_cortes.py)**: 62 comprobaciones, sin usar IA ni publicar nada.

---

## Instalación técnica

Necesitas Linux, Python 3 con `pyyaml`, `opencv` y `pillow`, `ffmpeg`, `yt-dlp`, una suscripción (Claude o Codex) y tres proyectos al lado, en `~/projetos/`: [inemavox](https://github.com/inematds/inemavox) (transcripción), [podcast-em-shorts](https://github.com/inematds/podcast-em-shorts/blob/main/README.es.md) (montaje vertical) y [yt-pub-x3](https://github.com/inematds/yt-pub-x3/blob/main/README.es.md) 0.25.12 o más reciente (cola y publicación).

```bash
git clone https://github.com/inematds/maquina-de-cortes ~/projetos/maquina-de-cortes && cd ~/projetos/maquina-de-cortes
cp maquinas/_exemplo.yaml maquinas/minhalive.yaml   # canal del directo, carpeta y canales que pueden recibir
./cortes.py cortar minhalive CODIGO_DO_VIDEO --tipo viral --ia melhor   # con "entregar: false": solo para ver
./cortes.py painel                                  # http://localhost:8241
```

¿Te ha gustado lo que has visto? Pon `entregar: true` en la ficha, instala el panel y el timer, y haz clic en **Liberar a máquina** (Poner en marcha la máquina):

```bash
cp systemd/maquina-de-cortes* ~/.config/systemd/user/ && systemctl --user daemon-reload
systemctl --user enable --now maquina-de-cortes-painel.service maquina-de-cortes@minhalive.timer
```

**Modelos de IA.** Cada etapa usa un nivel del archivo `~/.config/inema/modelos.env`. Créalo con los modelos de tu suscripción:

```bash
INEMA_CODEX_EXECUTOR=<modelo del día a día>
INEMA_CODEX_MENOR=<modelo más ligero>
INEMA_CLAUDE_SUPER=<modelo más potente>
```

¿Tienes solo una de las suscripciones? Cambia el `motor` de las etapas en `lib/ia.yaml` (`codex` o `claude`) y rellena las variables de ese motor. `./cortes.py ia` muestra cuál está en uso.

## Adónde va cada clip

Tú eliges los canales que reciben. **Cada clip sale en un solo canal: el mismo vídeo nunca se repite en otro.**

| Canales elegidos | ¿Decide el tema? | El clip sale en |
|---|---|---|
| ninguno | da igual | el canal del propio directo |
| uno | No | ese canal |
| varios | No | repartido entre ellos, un canal para cada clip |
| uno o varios | Sí | el elegido que mejor encaje; si no encaja ninguno, el clip te espera |

El canal del directo también está en la lista. Si eliges otros canales y quieres que siga recibiendo, elígelo también. Cambiar los canales afecta a lo que todavía no ha salido; lo que ya salió no se vuelve a enviar.

## Dónde configurar

Son dos sitios: la ficha de la máquina manda en el corte; la ficha del canal en yt-pub-x3 manda en la publicación.

**Ficha de la máquina:** `maquinas/<nome>.yaml`, una por canal de origen. El modelo comentado es `maquinas/_exemplo.yaml`.

| Qué | Campo | ¿Se cambia en el panel? |
|---|---|---|
| Canal de origen (nombre en el publicador) | `entrada.canal` | no |
| Canal de YouTube del que vienen los directos | `entrada.youtube_id` | no |
| Carpeta de los directos descargados y de los clips | `entrada.pasta` | no |
| Tipo de corte y potencia de la IA | `corte.tipo`, `corte.ia` | sí |
| Virales por directo y puntuación mínima | `corte.virais_por_live`, `corte.nota_minima` | no |
| Canales que reciben | `saida.escolhidos` | sí |
| El tema decide el canal | `saida.por_assunto` | sí |
| Lista de canales que se pueden elegir y el público de cada uno | `saida.canais` | no |
| Clips entregados por día en cada canal | `saida.max_por_canal_dia` | no |
| Directos cortados por día | `max_por_dia` | no |
| Entrega activada | `entregar` | no; el panel solo tiene el botón **Liberar a máquina** (Poner en marcha la máquina) |

La ficha se lee en cada ronda: no hace falta reiniciar nada. Lo que se haya elegido en el panel tiene prioridad sobre la ficha.

**Otro canal de origen:** copia el ejemplo a `maquinas/<nome>.yaml`, ejecuta `./cortes.py comecar <nome>` y activa el timer con `systemctl --user enable --now maquina-de-cortes@<nome>.timer`.

**Horario de la ronda:** `systemd/maquina-de-cortes@.timer`, copiado a `~/.config/systemd/user/`. Después de cambiarlo, ejecuta `systemctl --user daemon-reload` y reinicia el timer.

**Horarios de publicación, redes y miniaturas:** `canais/<canal>.yaml` de yt-pub-x3. Los horarios también se cambian en su panel, en el puerto 8090.

**Dónde está cada cosa**

| Qué | Ruta |
|---|---|
| Clips a la espera de entrega | `dados/cortes.db` (`CORTES_DB` lo cambia) |
| Directos, transcripciones y clips listos | la carpeta de `entrada.pasta`. Puede ser un enlace a otro disco: `ln -s /outro-disco/lives dados/lives`. Con el disco desconectado, la ronda da error en lugar de llenar el disco principal |
| Fichas y elecciones del panel | `maquinas/` (`CORTES_MAQUINAS` lo cambia) |
| Cola de publicación | `data/x3.db`, en yt-pub-x3 |
| Vídeos que ya están en la cola de publicación | `data/acervo/`, en yt-pub-x3 |
| Carpeta de yt-pub-x3 | `~/projetos/yt-pub-x3` (`CORTES_X3` lo cambia) |

Las colas son bases de datos: consúltalas y modifícalas desde los paneles, no directamente en el archivo.

## El proceso, de principio a fin

🧠 tú · ⚙️ script o timer · 🤖 IA de la suscripción

| # | Paso | Comando | Quién |
|---|---|---|---|
| 1 | Elegir el tipo de corte, la IA y la regla de canal | panel o `maquinas/<nome>.yaml` | 🧠 |
| 2 | Encontrar directos nuevos del canal de entrada | `cortes.py sincronizar <nome>` | ⚙️ |
| 3 | Transcribir: subtítulos de YouTube o Whisper local | dentro de `cortar` | ⚙️ |
| 4 | Elegir los fragmentos, por tema o por el gancho | `prompts/assunto.txt` · `prompts/viral.txt` | 🤖 |
| 5 | Revisar duración, solapamiento y puntuación mínima | dentro de `cortar` | ⚙️ |
| 6 | Descargar el directo y cortar | `cortes.py cortar <nome> <live>` | ⚙️ |
| 7 | Solo en el viral: tiempo de cada palabra, montaje 9:16 y revisión de imagen, sonido y texto | `podcast-em-shorts` | ⚙️ |
| 8 | Indicar con qué canales encaja cada clip | `prompts/canal.txt` | 🤖 |
| 9 | Ver los números, los clips y adónde irían | `cortes.py painel` · `cortes.py plano <nome>` | 🧠 |
| 10 | Mirar los clips, descartar lo que no sirva y poner en marcha la máquina | botón **Liberar a máquina** (Poner en marcha la máquina) en el panel | 🧠 |
| 11 | Entregar a yt-pub-x3, del mejor al peor, con límite por canal y por día | `cortes.py entregar <nome>`, solo con `entregar: true` y después de liberar | ⚙️ |
| — | La ronda completa, de madrugada | `cortes.py rodar <nome>` (`systemd/`, 01:35 y 03:35) | ⚙️ |

## Bloqueos de seguridad

- **La entrega viene desactivada** (`entregar: false`) y el panel no la activa: solo se activa cambiando la ficha.
- **Activada, todavía espera que mires el panel.** La ejecución programada no corta ni entrega hasta que hagas clic en **Liberar a máquina** (Poner en marcha la máquina), que aparece con `entregar: true`. Con `entregar: false`, solo funciona el ensayo a mano (`cortes.py cortar`). Abrir la página no la libera. El clic pasa el corte del x3 a esta máquina de una vez; si algo falla, el x3 vuelve a cortar y la máquina sigue parada. Para volver a detenerla: borra `maquinas/<nome>.liberada.json` y ejecuta `yt-pub-x3 passar-cortes <canal> --voltar`.
- **¿Apagaste el corte del x3 antes de poner en marcha la máquina?** Los directos que salgan mientras tanto entran en la cola con el clic; los antiguos quedan fuera.
- **El ensayo no sale repetido:** al liberar, los cortes por tema de directos que x3 ya cortó quedan fuera.
- **Solo un sistema corta a la vez.** La máquina rechaza la entrega mientras el corte de x3 esté activado en el canal de origen.
- **El panel no reescribe la ficha:** lo que eliges en él se guarda en `maquinas/<nome>.painel.json` y tiene prioridad sobre el tipo, la IA y las claves de la ficha.
- **Un clip sin canal elegido espera.** Si la IA falla al elegir por tema, el clip no acaba en el canal de origen por error.
- **x3 tiene que aceptar clips** (`enviar-arquivo --corte`). Sin eso, la máquina rechaza la entrega en lugar de colarse en la cola de los vídeos nuevos.
- **Un corte viral que no supera la revisión no sale**; se queda en el panel con el motivo.
- **IA solo mediante la suscripción.** No existe código de API. El modelo es un nivel de `~/.config/inema/modelos.env` (`cortes.py ia` muestra cuál está en uso).
- La base de datos de x3 nunca se abre desde aquí. Cada directo cortado se notifica con su comando (`registrar-live`), que recibe la transcripción para dar título, descripción y miniatura al directo.

## Miniaturas

La máquina no hace miniaturas. Las hace yt-pub-x3, justo después de publicar el clip:

- **Por tema (16:9):** la miniatura nace del título y la descripción del clip, en el generador elegido en el panel de modelos (`INEMA_IMAGEM_MOTOR__X3`). Con Agnes, la IA de textos elige un gancho de 2 a 4 palabras y una escena, la imagen se genera sin texto y el gancho se escribe mediante código. Con Codex, el texto ya viene en la imagen.
- **Viral (9:16):** no lleva miniatura. El titular ya está en la pantalla del vídeo.
- **Si la miniatura falla,** el vídeo queda publicado sin ella y x3 lo vuelve a intentar en el cambio diario de miniaturas.

## Archivos

- `cortes.py`: comandos · `lib/liberacao.py`: el bloqueo del panel · `lib/regra.py`: adónde va · `lib/assunto.py` y `lib/viral.py`: los dos tipos
- `lib/ia.yaml`: qué nivel de IA usa cada etapa · `marca/trocas.json`: nombres en los que la transcripción se equivoca
- `docs/REGRAS.md`: las reglas de corte, de canal y los bloqueos de seguridad

Pruebas: `python3 -m unittest tests.test_cortes` (sin IA, red, GPU ni publicación).

## Versión

0.4.4.
