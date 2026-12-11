# Motor — Especificação v1 (para o Claude construir)

**Data:** 2026-12-11
**Objetivo:** `python3 -m motor render roteiro.json --largura 1080 --fps 30` entrega um MP4 final pronto para postar. Saída perfeita em cada geração, sem retrabalho manual. O Muse escreve o roteiro (JSON); o motor renderiza.

## 1. Estado atual (2026-12-11)

- O motor existe no celular do Matheus (Termux). Caminhos vistos: `/root/CoC/data/`, `/root/.snyk-studio/ades/claude/ws/motor-termux/log.txt`, venv com `edge-tts` para a narração.
- O comando atual funciona parcialmente: renders travam e dão timeout, e o ambiente do Claude no celular bloqueia comandos (classificador) — o diagnóstico do Claude parou aí.
- Objetivo já definido por Matheus: motor **fixo, estável e avançado** — imagem animada por tom, áudio com o gerador existente (edge-tts), sem retrabalho.
- O código do motor **não está** na VM do Muse. Para o Claude trabalhar nele, o código precisa estar onde o Claude roda: ou no celular (onde já está) ou num repositório (ex: GitHub) que o Claude da VM alcance.

## 2. Contrato de entrada — `roteiro.json`

O Muse escreve o roteiro; o motor só renderiza. Campos:

```json
{
  "meta": {
    "titulo": "O ALGORITMO SABE — EP01",
    "duracao_s": 30,
    "plataforma": "reels",
    "formato": "1080x1920",
    "fps": 30
  },
  "cenas": [
    {
      "id": "hook",
      "inicio_s": 0,
      "fim_s": 3.3,
      "asset": "cena-hook.png",
      "movimento": "zoom_lento + varredura_de_luz",
      "texto_tela": "SEU CELULAR JÁ SABE"
    }
  ],
  "narracao": {
    "texto": "Seu celular acabou de prever o que você vai fazer.",
    "voz": "pt-BR",
    "velocidade": 1.0,
    "palavras": [
      {"palavra": "Seu", "inicio_s": 0.05, "fim_s": 0.28}
    ]
  },
  "legendas": {
    "estilo": "branco_com_contorno",
    "palavra_ativa_cor": "#FFD400",
    "posicao_y": "35-60% do topo",
    "max_palavras_por_cartao": 4
  },
  "sfx": [
    {"evento": "notificacao", "tempo_s": 0.5, "arquivo": "ding.mp3"}
  ],
  "loop": {"modo": "cauda_primeiro_frame", "cauda_s": 2.16},
  "creditos": {"texto": "Editado por Muse 🎬", "tempo_s": 26.0}
}
```

Regras do schema:
- `palavras` com tempos medidos no áudio real (nunca estimados): a legenda sincroniza por esses tempos.
- Cada cena tem `movimento` obrigatório — cena sem movimento é erro de validação, não aviso.
- `texto_tela` só existe quando o roteiro pede; o motor nunca inventa texto na imagem.

## 3. Regras de retenção (codificadas no motor, não opcionais)

Estas regras vêm do playbook do Muse e das correções do Matheus. O motor deve aplicá-las sempre; nenhuma delas é parâmetro que se desliga.

1. **Formato:** 9:16, 1080x1920, 30 fps, h264 + aac. Pico de áudio ≤ −1 dB, sem clipping.
2. **Stop-scroll:** o hook ocupa os 2 primeiros segundos — texto gigante + imagem que ilustra a premissa desde o frame 0.
3. **Micro-payoff:** um payoff parcial entre 3 e 6 segundos.
4. **Nunca um segundo parado:** movimento contínuo em todos os segundos. Punch-in aproximadamente a cada 2 segundos; mudança visual a cada 2–3 segundos.
5. **Movimento de verdade:** a cena nasce animada de acordo com a ideia do vídeo, não é efeito de câmera/zoom sobre imagem parada, nem ilustração literal da narração.
6. **Legendas:** 2–4 palavras por cartão, sincronizadas com os tempos medidos da narração (offset ≤ 0,10 s), branco com contorno escuro, entre 35% e 60% do topo, palavra ativa em amarelo-limão. Nenhum segundo de fala sem legenda; legenda some no silêncio.
7. **Loop (regra corrigida):** NUNCA congelar o começo — os primeiros frames têm que se mexer. O loop é SOMENTE o primeiro frame colocado na cauda do vídeo (últimos ~2 s = primeiro frame congelado).
8. **SFX:** um som em cada virada/evento, sincronizado com o tempo declarado.
9. **Créditos:** "Editado por Muse 🎬" visível antes do ponto do loop.
10. **Sem texto inventado:** o motor nunca gera letras, números, logos ou marcas d'água nas imagens. Texto só na edição, com timing e ortografia controlados.
11. **Sem imagem parada:** se uma cena não tiver movimento declarado, o render falha na validação.

## 4. Pipeline de render

1. **Parse e validação** do roteiro.json (schema + regras 5 e 11; falha com mensagem clara se inválido).
2. **Narração:** gerar o áudio com o gerador existente (edge-tts, voz pt-BR) e medir os tempos de cada palavra no áudio real.
3. **Animação das cenas:** aplicar o movimento declarado a cada cena (zoom, pan, varredura, elementos animados).
4. **Legendas:** compor os cartões a partir dos tempos medidos, no estilo declarado.
5. **SFX e mixagem:** som em cada evento, mixagem sem clipping.
6. **Loop:** cauda = primeiro frame congelado; começo intacto e em movimento.
7. **Créditos** antes do ponto do loop.
8. **Encode** final (1080x1920, 30 fps, h264 + aac).
9. **Verificação automática** (seção 5). Se falhar, o render falha com relatório — nunca entrega um vídeo com defeito conhecido.

## 5. Verificação automática (definition of done)

O render só é considerado pronto se passar em tudo:

- [ ] Especificações: 1080x1920, 30 fps, duração = roteiro, h264 + aac.
- [ ] Loop: diferença primeiro vs último frame < 1/255.
- [ ] Movimento: nenhum segundo com movimento abaixo do limiar (nenhum frame parado).
- [ ] Legendas: todas as palavras com offset ≤ 0,10 s em relação ao áudio medido.
- [ ] Áudio: narração presente em todos os blocos, pico ≤ −1 dB, sem clipping, sem silêncio morto.
- [ ] Sem texto inventado na imagem (checagem de OCR nos frames, se disponível).
- [ ] Créditos visíveis antes do loop.

## 6. Saídas do render

- `saida.mp4` — vídeo final.
- `saida.srt` — legendas.
- `saida-capa.jpg` — thumbnail do frame 0.
- `saida-relatorio.json` — resultado de cada item da verificação (passou/falhou + valores medidos).

## 7. Compatibilidade (não quebrar o que existe)

- Manter o comando atual: `python3 -m motor render roteiro.json --largura 1080 --fps 30`.
- Manter edge-tts para narração e ffmpeg para encode.
- Nada de API paga. Nada de serviço que precise de cartão.

## 8. O que NÃO fazer

- Não congelar o começo do vídeo para fazer loop.
- Não gerar texto dentro das imagens.
- Não entregar vídeo com defeito conhecido (a verificação existe para isso).
- Não depender de conexão com API paga para renderizar.
