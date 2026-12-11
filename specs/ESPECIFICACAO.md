# Especificação funcional do Motor V1

Fonte: especificação enviada por Matheus em 11/12/2026. Este arquivo resume os requisitos operacionais; em caso de divergência, a especificação original do usuário prevalece.

## Objetivo
`python3 -m motor render roteiro.json --largura 1080 --fps 30` produz MP4 vertical pronto para publicação.

## Entrada
JSON com `meta`, `cenas`, `narracao`, `legendas`, `sfx`, `loop` e `creditos`.

Regras:
- cada cena exige `movimento`;
- `texto_tela` é opcional e nunca pode ser inventado;
- os tempos de palavras devem vir do áudio efetivamente gerado, não de estimativas.

## Saída
`saida.mp4`, `saida.srt`, `saida-capa.jpg`, `saida-relatorio.json`.

## Regras fixas
- 9:16, 1080x1920, 30 FPS, H.264 + AAC;
- áudio com pico máximo de -1 dBTP (o Claude deve implementar medição verdadeira de true peak; não confundir peak simples com true peak);
- hook visual desde o frame zero;
- payoff entre 3 e 6 segundos;
- movimento contínuo e mudanças visuais frequentes;
- legendas de 2–4 palavras, alinhadas ao áudio em até 100 ms;
- primeiro frame permanece em movimento no início; somente uma cópia congelada do primeiro frame é anexada à cauda;
- SFX sincronizados;
- créditos antes da cauda;
- nenhuma palavra, logo ou marca d'água pode ser inventada dentro das imagens;
- falha fechada: não entregar MP4 se uma verificação obrigatória falhar.

## Compatibilidade
Manter Edge-TTS, FFmpeg e o comando CLI atual. Não depender de APIs pagas.
