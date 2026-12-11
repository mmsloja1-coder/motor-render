# Motor Render V1

Motor local de vídeos verticais (9:16, 1080x1920, 30 fps) com Python + FFmpeg.
O motor **não sintetiza voz e não inventa texto**: recebe o roteiro JSON, o
asset de cada cena e o **áudio da narração do autor com tempos por palavra
medidos** (`narracao.audio` + `narracao.palavras`), e renderiza cenas
animadas, legendas ASS (palavra ativa colorida), SFX, créditos e a cauda de
loop — nunca congelando o início.

Contrato e regras de retenção: [`specs/ESPECIFICACAO.md`](specs/ESPECIFICACAO.md).
Fases de trabalho: [`specs/CLAUDE_TASKS.md`](specs/CLAUDE_TASKS.md).

## Requisitos
- Python 3.10+
- FFmpeg e ffprobe no PATH
- **Sem dependência de API externa** (o áudio da narração é um arquivo)

## Instalação
```bash
git clone https://github.com/mmsloja1-coder/motor-render.git
cd motor-render
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

No Windows: `.venv\\Scripts\\activate`.

## Comandos
```bash
python -m motor validate exemplos/roteiro-exemplo.json
python -m motor render roteiro.json --largura 1080 --fps 30 --saida ./saida
pytest
```

O comando preservado pela especificação é:

```bash
python3 -m motor render roteiro.json --largura 1080 --fps 30
```

## Contrato do roteiro
Veja [`exemplos/roteiro-exemplo.json`](exemplos/roteiro-exemplo.json).
Campos relativos aos assets, `narracao.audio` e SFX resolvem a partir da
pasta do arquivo JSON. O schema (`motor/schema.py`) rejeita o roteiro em
erro, apontando o caminho JSON do problema (ex.: `cenas[0].movimento`).

Pontos do contrato:
- `meta.duracao_s` é a duração **total da saída, cauda inclusa**; o corpo
  animado ocupa `[0, duracao_s - cauda_s]`;
- cada cena exige `movimento` reconhecido (`zoom_lento + varredura_de_luz`
  e outros átomos; `static` é rejeitado — "nunca um segundo parado");
- `texto_tela` é opcional por cena — o motor exibe o que vem do JSON e
  nunca inventa texto;
- `narracao.palavras` traz os tempos medidos da gravação do autor; a
  narração termina antes do ponto do loop;
- créditos visíveis antes do ponto do loop; cauda = cópia congelada do
  primeiro frame.

## Saídas
- `saida.srt` — legendas (saída auxiliar);
- `saida.ass` — legendas estilizadas (palavra ativa em cor, 35–60% do topo);
- `saida-relatorio.json` — relatório de verificação com valores medidos;
- `saida.mp4`, `saida-capa.jpg` — gerados quando o pipeline visual
  (Fases 4–6) for concluído.

## Estado atual
Fases 1–2 concluídas (validação completa do contrato; narração por áudio
externo + alinhamento medido + legendas SRT/ASS). O pipeline visual
(movimento das cenas, cauda de loop, créditos, mixagem), o QA forte e o
teste ponta a ponta são as Fases 3–6 — o comando `render` ainda termina com
relatório `incomplete`, sem MP4 final, até essas fases.
