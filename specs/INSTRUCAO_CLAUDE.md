# Motor de Renderização V1

Base inicial para o motor descrito em `ESPECIFICACAO.md`. Projeto Python modular, pensado para Termux/Linux, usando FFmpeg e Edge-TTS sem APIs pagas.

## Estado desta entrega

Esta é a **base de implementação para o Claude concluir**, não uma alegação de que todos os critérios de qualidade já estejam resolvidos. O CLI, validação, estrutura, geração de voz e utilitários estão preparados. O Claude deve completar e testar o pipeline audiovisual, especialmente movimento semântico, sincronização fina, mixagem e verificações automáticas.

## Requisitos

- Python 3.10+
- FFmpeg e FFprobe instalados e acessíveis no `PATH`
- `edge-tts`
- Pillow
- (Opcional) pytest para testes

No Termux, instale FFmpeg pelo gerenciador de pacotes disponível no seu ambiente e instale as dependências Python em um ambiente virtual.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Comando preservado

```bash
python3 -m motor render roteiro.json --largura 1080 --fps 30
```

Saídas esperadas:
- `saida.mp4`
- `saida.srt`
- `saida-capa.jpg`
- `saida-relatorio.json`

Por padrão, os arquivos são gravados no diretório atual. O Claude deve preservar o comando acima ao completar a implementação.

## Primeiro teste

```bash
python -m motor validate exemplos/roteiro-exemplo.json
```

Para renderizar, coloque os assets referenciados no JSON no mesmo diretório do roteiro (ou use caminhos absolutos).

## Estrutura

- `motor/cli.py`: interface de linha de comando
- `motor/schema.py`: validação do contrato e regras obrigatórias
- `motor/tts.py`: geração Edge-TTS e captura de eventos de palavra
- `motor/subtitles.py`: montagem SRT e cartões
- `motor/render.py`: orquestração do pipeline
- `motor/ffmpeg.py`: execução de FFmpeg/FFprobe
- `motor/report.py`: relatório de verificação
- `tests/`: testes iniciais

Leia `CLAUDE_TASKS.md` e implemente as fases na ordem indicada.
