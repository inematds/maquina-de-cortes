# Máquina de Cortes

[![Máquina de Cortes: your live stream turns into ready-made clips](guia/assets/banner-en.jpg)](https://inematds.github.io/maquina-de-cortes/guia/en/)

**🇧🇷 [Português](README.md) · 🇺🇸 [English](README.en.md) · 🇪🇸 [Español](README.es.md)**

## What it is

Máquina de Cortes (nickname: x4v) is a free kit for people who live stream on YouTube and want to make the most of the whole stream. It finds the best segments, builds each one as its own video and shows everything in a dashboard on your computer. You discard what you don't like, choose which channels receive the clips, and only then does it start delivering. Each clip goes out on one channel only, so no video is repeated. You need a computer running Linux and a Claude or ChatGPT subscription. Publishing to YouTube is handled by another free kit, [yt-pub-x3](https://github.com/inematds/yt-pub-x3/blob/main/README.en.md).

## 📖 User guide

Complete guide, with nothing technical: **https://inematds.github.io/maquina-de-cortes/guia/en/**

## Ask your AI

Open Claude Code or Codex in a folder of yours and paste:

```text
Read the repository https://github.com/inematds/maquina-de-cortes (the README explains everything, including installation). Explain to me in plain language what it does and what it doesn't do. Check whether my computer has what it requires and tell me what's missing. Don't install or change anything before I say yes. Once I say yes: download the kit and the three projects it uses, create my channel's config file with me and run the tests. Then clip one of my live streams just so I can see it, with delivery turned off, and open the dashboard. Never click Liberar a máquina (Start the machine) for me.
```

## What it doesn't do

- It doesn't publish: it delivers to the yt-pub-x3 queue, which publishes on its own schedule.
- It doesn't predict audience: the viral score compares segments from the same live stream.
- It delivers nothing before you click **Liberar a máquina** (Start the machine).

## How much it costs

The guide and the kit are free. You need to already have a Claude or ChatGPT subscription and a computer running Linux: check subscription prices on each one's official website. The machine doesn't use any pay-per-use service.

- **🧠 AI by subscription:** reads what is said in the stream, picks the segments and, if you want, the channel. It uses up your plan's limit.
- **⚙️ Program on your machine:** downloads, transcribes, clips, assembles and checks. It uses no AI.

## What's in the kit

This kit helps you turn each live stream into ready-made clips, choosing what goes out and on which channel. For that, you get:

**The main pieces**

- **[Dashboard on your computer](painel/index.html)**: numbers, the list of clips per live stream with links and what has already been published, the videos, and the buttons to choose, discard and release.
- **[Clips by topic](lib/assunto.py)**: splits the stream by theme, into videos of 2 to 15 minutes.
- **[Viral clips](lib/viral.py)**: finds the segments that hook viewers and builds them in vertical format, with headline and captions.
- **[Channel choice](lib/regra.py)**: sends each clip to just one of the channels you selected.
- **[Overnight run](systemd/maquina-de-cortes@.timer)**: looks for a new stream, clips it and delivers gradually, after you say yes.

**What else is included**

- **[Sample config file](maquinas/_exemplo.yaml)**: the commented template for the live stream channel, the receiving channels and the limits.
- **[Ready-made AI prompts](prompts/)**: teach how to pick segments and channels; you can adapt them.
- **[Name list](marca/trocas.json)**: fixes the names that transcription tends to get wrong.
- **[Tests](tests/test_cortes.py)**: 61 checks, without using AI or publishing anything.

---

## Technical installation

You need Linux, Python 3 with `pyyaml`, `opencv` and `pillow`, `ffmpeg`, `yt-dlp`, a subscription (Claude or Codex) and three projects alongside it, in `~/projetos/`: [inemavox](https://github.com/inematds/inemavox) (transcription), [podcast-em-shorts](https://github.com/inematds/podcast-em-shorts/blob/main/README.en.md) (vertical editing) and [yt-pub-x3](https://github.com/inematds/yt-pub-x3/blob/main/README.en.md) 0.25.12 or newer (queue and publishing).

```bash
git clone https://github.com/inematds/maquina-de-cortes ~/projetos/maquina-de-cortes && cd ~/projetos/maquina-de-cortes
cp maquinas/_exemplo.yaml maquinas/minhalive.yaml   # live stream channel, folder and channels that can receive
./cortes.py cortar minhalive CODIGO_DO_VIDEO --tipo viral --ia melhor   # with "entregar: false": preview only
./cortes.py painel                                  # http://localhost:8241
```

Like what you saw? Set `entregar: true` in the config file, install the dashboard and the timer, and click **Liberar a máquina** (Start the machine):

```bash
cp systemd/maquina-de-cortes* ~/.config/systemd/user/ && systemctl --user daemon-reload
systemctl --user enable --now maquina-de-cortes-painel.service maquina-de-cortes@minhalive.timer
```

**AI models.** Each step uses a tier from the file `~/.config/inema/modelos.env`. Create it with your subscription's models:

```bash
INEMA_CODEX_EXECUTOR=<everyday model>
INEMA_CODEX_MENOR=<lighter model>
INEMA_CLAUDE_SUPER=<strongest model>
```

Have only one of the subscriptions? Change the `motor` of the steps in `lib/ia.yaml` (`codex` or `claude`) and fill in that engine's variables. `./cortes.py ia` shows what is in effect.

## Where each clip goes

You choose the receiving channels. **Each clip goes out on one channel only: the same video is never repeated on another.**

| Channels chosen | Does the topic decide? | The clip goes out on |
|---|---|---|
| none | either way | the live stream's own channel |
| one | No | that channel |
| several | No | split among them, one channel per clip |
| one or several | Yes | the chosen one that fits best; if none fits, the clip waits for you |

The live stream channel is also on the list. If you choose other channels and want it to keep receiving clips, choose it too. Changing channels applies to what hasn't gone out yet; what has already gone out isn't sent again.

## Where to configure

There are two places: the machine's config file controls clipping; the channel's config file in yt-pub-x3 controls publishing.

**Machine config file:** `maquinas/<nome>.yaml`, one per source channel. The commented template is `maquinas/_exemplo.yaml`.

| What | Field | Changeable in the dashboard? |
|---|---|---|
| Source channel (name in the publisher) | `entrada.canal` | no |
| YouTube channel the live streams come from | `entrada.youtube_id` | no |
| Folder for downloaded streams and clips | `entrada.pasta` | no |
| Clip type and AI strength | `corte.tipo`, `corte.ia` | yes |
| Viral clips per stream and minimum score | `corte.virais_por_live`, `corte.nota_minima` | no |
| Receiving channels | `saida.escolhidos` | yes |
| The topic decides the channel | `saida.por_assunto` | yes |
| List of channels that can be chosen and each one's audience | `saida.canais` | no |
| Clips delivered per day on each channel | `saida.max_por_canal_dia` | no |
| Streams clipped per day | `max_por_dia` | no |
| Delivery turned on | `entregar` | no; the dashboard only has the **Liberar a máquina** (Start the machine) button |

The config file is read on every run: there's no need to restart anything. What was chosen in the dashboard overrides the config file.

**Another source channel:** copy the sample to `maquinas/<nome>.yaml`, run `./cortes.py comecar <nome>` and turn on the timer with `systemctl --user enable --now maquina-de-cortes@<nome>.timer`.

**Run time:** `systemd/maquina-de-cortes@.timer`, copied to `~/.config/systemd/user/`. After changing it, run `systemctl --user daemon-reload` and restart the timer.

**Publishing times, social networks and thumbnails:** `canais/<canal>.yaml` in yt-pub-x3. Publishing times can also be changed in its dashboard, on port 8090.

**Where everything is**

| What | Path |
|---|---|
| Clips waiting for delivery | `dados/cortes.db` (`CORTES_DB` changes it) |
| Live streams, transcripts and finished clips | the `entrada.pasta` folder. It can be a link to another disk: `ln -s /outro-disco/lives dados/lives`. If the disk is offline, the run fails instead of filling up the main disk |
| Config files and dashboard choices | `maquinas/` (`CORTES_MAQUINAS` changes it) |
| Publishing queue | `data/x3.db`, in yt-pub-x3 |
| Videos already in the publishing queue | `data/acervo/`, in yt-pub-x3 |
| yt-pub-x3 folder | `~/projetos/yt-pub-x3` (`CORTES_X3` changes it) |

The queues are databases: view and change them through the dashboards, not directly in the file.

## The process, from start to finish

🧠 you · ⚙️ script or timer · 🤖 subscription AI

| # | Step | Command | Who |
|---|---|---|---|
| 1 | Choose the clip type, the AI and the channel rule | dashboard or `maquinas/<nome>.yaml` | 🧠 |
| 2 | Find new streams on the source channel | `cortes.py sincronizar <nome>` | ⚙️ |
| 3 | Transcribe: YouTube captions or local Whisper | inside `cortar` | ⚙️ |
| 4 | Pick the segments, by topic or by hook | `prompts/assunto.txt` · `prompts/viral.txt` | 🤖 |
| 5 | Check length, overlap and minimum score | inside `cortar` | ⚙️ |
| 6 | Download the stream and clip it | `cortes.py cortar <nome> <live>` | ⚙️ |
| 7 | Viral only: timing of each word, 9:16 editing and a check of picture, sound and text | `podcast-em-shorts` | ⚙️ |
| 8 | Say which channels each clip fits | `prompts/canal.txt` | 🤖 |
| 9 | See the numbers, the clips and where they would go | `cortes.py painel` · `cortes.py plano <nome>` | 🧠 |
| 10 | Review the clips, discard what doesn't work and let the machine go | **Liberar a máquina** (Start the machine) button in the dashboard | 🧠 |
| 11 | Deliver to yt-pub-x3, from best to worst, with a limit per channel and per day | `cortes.py entregar <nome>`, only with `entregar: true` and after releasing | ⚙️ |
| — | The full run, overnight | `cortes.py rodar <nome>` (`systemd/`, 01:35 and 03:35) | ⚙️ |

## Safeguards

- **Delivery starts turned off** (`entregar: false`) and the dashboard doesn't turn it on: only editing the config file does.
- **When turned on, it still waits for you to look at the dashboard.** The scheduled run does not cut or deliver until you click **Liberar a máquina** (Start the machine), which appears with `entregar: true`. With `entregar: false`, only the manual dry run (`cortes.py cortar`) works. Opening the page does not release it. The click moves x3's cutting over here in one go; if anything fails, x3 resumes cutting and the machine stays stopped. To stop it again: delete `maquinas/<nome>.liberada.json` and run `yt-pub-x3 passar-cortes <canal> --voltar`.
- **Turned off x3's cutting before releasing?** Live streams aired in the meantime join the queue when you click; older ones stay out.
- **The trial run doesn't go out twice:** on release, topic clips from streams that x3 has already clipped are left out.
- **Only one system clips at a time.** The machine refuses delivery while x3 clipping is turned on for the source channel.
- **The dashboard doesn't rewrite the config file:** the choice made there is stored in `maquinas/<nome>.painel.json` and overrides the type, the AI and the switches in the config file.
- **A clip with no chosen channel waits.** If the AI fails to choose by topic, the clip doesn't end up on the source channel by mistake.
- **x3 must accept clips** (`enviar-arquivo --corte`). Without that, the machine refuses delivery instead of jumping the queue of new videos.
- **A viral clip that fails the check doesn't go out**; it stays in the dashboard with the reason.
- **AI by subscription only.** There is no API code. The model is a tier from `~/.config/inema/modelos.env` (`cortes.py ia` shows which one is in effect).
- The x3 database is never opened from here. Each clipped stream is reported through its command (`registrar-live`), which receives the transcript to give the stream a title, description and thumbnail.

## Thumbnails

The machine doesn't make thumbnails. yt-pub-x3 does, right after the clip is published:

- **By topic (16:9):** the thumbnail is created from the clip's title and description, using the generator chosen in the model dashboard (`INEMA_IMAGEM_MOTOR__X3`). With Agnes, the text AI picks a 2- to 4-word hook and a scene, the art comes out without text and the hook is written by code. With Codex, the text already comes in the art.
- **Viral (9:16):** has no thumbnail. The headline is already on screen in the video.
- **If the thumbnail fails,** the video stays up without it and x3 tries again during the daily thumbnail swap.

## Files

- `cortes.py`: commands · `lib/liberacao.py`: the dashboard lock · `lib/regra.py`: where it goes · `lib/assunto.py` and `lib/viral.py`: the two types
- `lib/ia.yaml`: which AI tier each step uses · `marca/trocas.json`: names that transcription gets wrong
- `docs/REGRAS.md`: the clipping rules, channel rules and safeguards

Tests: `python3 -m unittest tests.test_cortes` (no AI, network, GPU or publishing).

## Version

0.4.2.
