# Motor Render

Motor modular de vídeos verticais com Python + FFmpeg. Gera narração com Edge-TTS, anima cenas com movimento, sincroniza legendas, mistura música/efeitos e executa QA antes de considerar o MP4 pronto.

## Requisitos
- Python 3.10+
- FFmpeg e ffprobe no PATH
- Conexão com internet para Edge-TTS (voz neural gratuita)

## Instalação
```bash
git clone https://github.com/mmsloja1-coder/motor-render.git
cd motor-render
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

No Windows: `.venv\\Scripts\\activate`.

## Renderizar
```bash
python -m motor validate roteiro.example.json
python -m motor render roteiro.example.json --output saida/video.mp4
python -m motor qa saida/video.mp4
```

O roteiro aceita caminhos locais para imagens, música e efeitos. Cada cena pode definir texto, imagem, duração, voz e efeitos. A duração da cena é estendida automaticamente quando a narração é maior que o tempo solicitado.

## Estrutura do roteiro
Veja [roteiro.example.json](roteiro.example.json). Caminhos relativos são resolvidos a partir da pasta do arquivo JSON.

## Limites atuais
O motor entrega um pipeline funcional de primeira versão: cenas com zoom/pan, voz Edge-TTS, legendas SRT queimadas no vídeo, música/efeitos e validação técnica. Transições avançadas, tracking de palavras e animações 2D/3D complexas são evoluções futuras.

## Testes
```bash
pytest
```
