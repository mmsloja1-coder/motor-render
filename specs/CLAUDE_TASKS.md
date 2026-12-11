# Instruções para Claude — concluir o Motor V1

> **Reescopo da Fase 2 (2026-12-11, Matheus):** a narração **NÃO é gerada
> pelo motor**. O motor recebe o **áudio externo** do Muse (`narracao.audio`)
> e os **tempos por palavra** medidos nesse áudio (`narracao.palavras`) e usa
> esses tempos para gerar as legendas (SRT auxiliar + ASS com palavra ativa
> colorida). `motor/tts.py` e a dependência `edge-tts` **foram removidos**.
> A Fase 2 foi cumprida nesse escopo; as Fases 3–6 (pipeline visual, cauda
> de loop, mixagem, QA) seguem a seguir.

Você está trabalhando sobre uma base inicial. Não reescreva tudo sem necessidade e não declare pronto algo que não foi executado e verificado.

## Regras de trabalho
1. Leia `ESPECIFICACAO.md`, `README.md` e todo o código antes de alterar.
2. Preserve o comando:
   `python3 -m motor render roteiro.json --largura 1080 --fps 30`
3. Trabalhe em fases pequenas. Ao final de cada fase: liste arquivos alterados, testes executados, resultados reais e limitações.
4. Não invente resultados de teste. Se não puder executar FFmpeg/Edge-TTS, diga explicitamente.
5. Não use APIs pagas, serviços com cartão, nem substitua Edge-TTS/FFmpeg.
6. Não remova validações para fazer um render passar.
7. Nunca transforme `zoom` em justificativa para afirmar que existe animação semântica. A especificação exige movimento de cena de acordo com a ideia. Quando o asset for uma imagem estática, explique a limitação e implemente o melhor mecanismo local possível, sem falsificar a verificação.
8. O primeiro frame do vídeo deve estar em movimento. A cauda deve conter somente uma cópia congelada desse primeiro frame; não congele o início.
9. Não gere texto dentro dos assets. `texto_tela`, legendas e créditos são camadas de edição controladas.
10. O relatório deve registrar valores medidos, não apenas `true/false`.

## Fase 1 — ambiente e validação
- Verifique Python, FFmpeg, FFprobe e Edge-TTS.
- Complete `motor/schema.py` para validar todos os tipos, campos, intervalos e arquivos referenciados.
- Valide duração, formato, FPS, cenas ordenadas/sem lacunas indevidas, movimentos reconhecidos, palavras com tempos válidos e configuração de loop.
- Mensagens de erro devem apontar o caminho JSON, por exemplo `cenas[0].movimento`.
- Rode os testes e acrescente casos inválidos.

## Fase 2 — narração e alinhamento real
- Complete `motor/tts.py` usando os eventos `WordBoundary` do Edge-TTS no áudio efetivamente gerado.
- Converta offsets/durações para segundos corretamente.
- Não estime tempos por divisão de duração ou velocidade média.
- Trate pontuação, eventos duplicados, palavras ausentes e variações de voz.
- Se o Edge-TTS não fornecer alinhamento confiável, falhe com diagnóstico claro; não invente timestamps.

## Fase 3 — legendas
- Gerar SRT com os tempos reais.
- Agrupar em cartões de 2–4 palavras, respeitando pausas e limites de leitura.
- Palavra ativa em amarelo-limão, demais em branco, contorno escuro.
- Posição vertical entre 35% e 60% do topo.
- Garantir offset máximo de 100 ms e ausência de fala sem legenda.
- O SRT padrão não representa palavra ativa colorida; use ASS para renderização estilizada e mantenha SRT como saída auxiliar.

## Fase 4 — render e movimento
- Renderizar cenas no formato 1080x1920, 30 FPS, H.264/AAC.
- Implementar movimentos reconhecidos por cena e validar cada nome de movimento.
- A animação deve refletir a intenção visual da cena. Não classificar um simples zoom em imagem parada como movimento semântico.
- Criar transições sem frames pretos, congelamentos acidentais ou descontinuidade.
- Não inserir texto que não esteja explicitamente no JSON.
- Preservar áudio e duração do roteiro.

## Fase 5 — áudio, SFX e loop
- Mixar narração e SFX nos tempos declarados.
- Medir loudness e true peak; limitar a -1 dBTP sem clipping.
- Não remover respirações/pausas narrativas legítimas; detectar silêncio morto conforme critério documentado.
- Extrair o primeiro frame do vídeo já renderizado e anexar sua cópia congelada apenas na cauda, pelo tempo configurado.
- Ajustar a duração para corresponder ao contrato e esclarecer se `duracao_s` inclui ou exclui a cauda. Não assumir silenciosamente.

## Fase 6 — QA e entrega
- Verificar resolução, FPS, duração, codecs, loop, movimento por segundo, áudio, legendas e créditos.
- Loop: comparar o frame inicial com o último frame conforme a tolerância definida.
- Movimento: usar métrica documentada e evitar falso positivo causado por ruído/legendas.
- OCR é opcional; se indisponível, registrar `not_checked`, nunca `passed`.
- Gerar `saida-relatorio.json` com métrica, limite, resultado e diagnóstico por item.
- Se qualquer requisito obrigatório falhar, não deixar `saida.mp4` com aparência de entrega válida. Escrever relatório de falha e retornar código diferente de zero.

## Fase 7 — testes ponta a ponta
- Criar roteiro e assets mínimos de teste.
- Executar render real no ambiente disponível.
- Inspecionar MP4 com FFprobe e frames extraídos.
- Testar falhas: asset ausente, movimento ausente, áudio ausente, palavra sem timing, SFX ausente e loop inválido.
- Atualizar README com comandos reproduzíveis.

## Formato da resposta ao Matheus
Ao terminar cada fase, informe:
- O que foi implementado.
- Arquivos alterados.
- Comandos executados.
- Testes que passaram/falharam.
- O que falta.
- Se o motor está ou não pronto para produzir vídeos publicáveis.

Comece pela Fase 1. Não tente implementar todas as fases em uma única alteração gigante.
