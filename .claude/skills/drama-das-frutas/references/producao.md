# Produção automática — passo a passo por cargo

Todos os cargos leem e atualizam **`producao.json`**, que fica na pasta do episódio. Ele é a fonte da verdade da produção: registra o que já foi gerado, onde está e o que falta. Ninguém gera de novo uma coisa que já está marcada como `ok`.

```json
{
  "flow_id": "…",
  "video_ia_disponivel": false,
  "personagens": {"bento": {"node_id": "…", "generation_id": "…", "url": "…", "arquivo": "assets/personagem-bento.png", "status": "ok"}},
  "cenas": [
    {"n": 1,
     "imagem": {"node_id": "…", "generation_id": "…", "url": "…", "arquivo": "assets/cena01.png", "status": "ok"},
     "video":  {"node_id": "…", "url": "…", "arquivo": "assets/cena01.mp4", "status": "pulado"},
     "audio":  {"node_id": "…", "url": "…", "arquivo": "assets/narr01.mp3", "status": "ok"},
     "legenda": "Ele achava que era só uma *mancha*"}
  ],
  "voz": {"voice_id": "…", "nome": "…", "modelo": "eleven_v3"},
  "musica": {"node_id": "…", "url": "…", "arquivo": "assets/musica.mp3", "status": "ok"},
  "final": "final.mp4"
}
```

## Dependências
`pip install -r .claude/skills/drama-das-frutas/scripts/requirements.txt`. Na primeira execução, o modelo de profundidade (cerca de 100 MB) é baixado do Hugging Face com `HF_HUB_DISABLE_XET=1`; o script já define isso sozinho.

## Regras gerais (ElevenLabs)

- **Use um flow só por episódio.** O produtor cria com `creative_create_flow` e grava o `flow_id`.
- **Toda geração é assíncrona.** Depois de disparar, chame `creative_get_flow_run_status` até `all_completed` ou `has_failures`. As URLs dos arquivos vêm em `content_url` / `master_url`.
- **Nunca dispare de novo uma geração que falhou sem registrar o motivo.** Tente de novo no máximo 1 vez, com o prompt ajustado.
- **Use `generations_count: 1`** em imagem, voz e música. O fluxo é automático, sem escolha manual de variação.
- **Antes do lote, peça uma estimativa** com `estimate_only: true` e registre o custo previsto em `producao.json`.

## 1. Produtor (sessão principal)
1. Crie o flow e o `producao.json`.
2. Teste se vídeo com IA está liberado: chame `creative_get_model_schema(video-generation, bytedance-seedance-v2.5)`. Se responder "needs a paid plan", grave `video_ia_disponivel: false`.
3. Dispare os cargos na ordem: **Designer → (Narrador em paralelo) → Diretor revisa as imagens → Editor**.

## 2. Designer — imagens
Para cada personagem, e depois para cada cena:
1. Crie o nó: `creative_add_flow_node(node_type="image-generation", model_id="gpt-image-2.5-sunburst", prompt=<prompt do 02-design.md>, model_parameters={"aspect_ratio":"9:16","resolution":"1K","quality":"high","background":"auto"})`.
   - **O formato 9:16 vai no parâmetro.** Escrito no prompt ele é ignorado.
2. **Para manter a consistência,** ligue a imagem de referência do personagem ao nó da cena. Use `creative_add_flow_asset_node(modality="image", generation_id=<ref>)` e depois `creative_connect_flow_nodes(target_port="images")`. No prompt, escreva: "keep the exact same character design as the reference image".
3. Rode: `creative_run_flow_nodes(node_ids=[…], generations_count=1)`. Pode rodar todas as cenas no mesmo chamado.
4. Veja o resultado com `creative_get_generations` (não gasta créditos). Se houver deformação grave (mãos, rosto, pele humana no lugar da fruta, texto na imagem), ajuste o prompt e gere de novo uma vez.
5. Grave `node_id`, `generation_id`, `url` e `status` em `producao.json`.

## 3. Narrador — voz
1. Escolha a voz com `creative_list_voices(languages=["pt"], …)` a partir do perfil do `03-narracao.md`. Grave `voice_id` e o nome. Use a mesma voz no episódio todo.
2. Para cada cena, crie e rode um nó de fala: `creative_generate_speech(flow_id, model_id="eleven_v3", voice_id, prompt=<texto da cena com tags [tenso], [sussurrando]…>, generations_count=1)`.
   - Use os modelos `eleven_v3` / `eleven_v4`, que interpretam as tags. Em outros modelos, tire as tags.
   - **Gere um áudio por cena,** e não o texto inteiro de uma vez. A montagem usa a duração de cada áudio para sincronizar imagem e legenda.
3. Grave a URL de cada áudio em `cenas[n].audio`.
4. Preencha `cenas[n].legenda` com o texto falado **sem as tags** e com a palavra-chave entre `*asteriscos*`.

## 4. Diretor — revisão das mídias
- Veja cada imagem com `creative_get_generations`, até 4 por chamada. Aplique o checklist de design: consistência do personagem, pele de fruta, 9:16, área de legenda livre, emoção certa.
- Para cada falha, aponte a cena e a correção do prompt. O Designer regera **só as cenas reprovadas**, em no máximo 1 rodada.

## 5. Editor — animação, música, download e montagem
1. **Animação.** Escolha a primeira opção disponível, nesta ordem:
   - **a) Vídeo IA no ElevenLabs:** só se `video_ia_disponivel: true`, que exige plano pago. Crie um nó `video-generation` ligado à imagem da cena (`start_frame`), use o prompt de animação do `02-design.md` com 5–6 s e confirme o custo com `estimate_only` antes.
   - **b) Wan 2.2 no Hugging Face (gratuito, cota diária de GPU):** use só nas **2–3 cenas-chave** (gancho e virada). Chame `dynamic_space(invoke, "zerogpu-aoti/wan2-2-fp8da-aoti-faster")` com `input_image` igual à URL da imagem e `prompt` igual ao prompt de animação, por 3,5–5 s.
     - Se responder "invoke is disabled" ou estourar a cota, siga para a opção c.
     - O download do vídeo do `*.hf.space` precisa desse host liberado na rede do ambiente.
   - **c) Parallax 2.5D (gratuito, ilimitado, padrão):** não precisa fazer nada além de deixar a cena como imagem no `montagem.json`. O script de montagem roda `animar_parallax.py` sozinho. Ele estima a profundidade com IA, separa o personagem do fundo e move a câmera em 3D.
     - Escolha o movimento por cena no campo `"mov"`, combinando com a emoção:
       - `push_in`: tensão, aproximação;
       - `pull_out`: solidão, revelação do ambiente;
       - `pan_esq` / `pan_dir`: transição, olhar;
       - `sobe`: esperança;
       - `desce`: derrota;
       - `orbita`: dúvida, vertigem;
       - `drama`: revelação ou choque, com tremor.
     - Os campos `"tremor": true` e `"flicker": true` reforçam o suspense.
     - Varie o movimento entre cenas seguidas.
   - Marque em `cenas[n].video.status` qual opção foi usada (`elevenlabs`, `wan`, `parallax`).
2. **Música:** `creative_add_flow_node(node_type="music", model_id="eleven_music_v2_5", prompt=<clima da trilha>, model_parameters={"duration_seconds": <duração total>, "instrumental": true})`. Depois rode o nó com `generations_count=1`.
3. **Download:** escreva `downloads.json` (lista de `{url, arquivo}`) com tudo que tem `status: ok`. Depois rode:
   `python3 .claude/skills/drama-das-frutas/scripts/baixar_assets.py producoes/<episodio>/downloads.json`
   As URLs são assinadas e expiram. Se der erro 403, pegue as URLs de novo com `creative_get_generations`.
4. **Montagem:** escreva `montagem.json` no **modo cenas** e rode o script de montagem:
   ```json
   {"saida": "final.mp4", "musica": "assets/musica.mp3", "volume_musica": 0.12,
    "cenas": [{"visual": "assets/cena01.mp4 ou .png", "audio": "assets/narr01.mp3",
               "legenda": "Ele achava que era só uma *mancha*", "mov": "push_in"}]}
   ```
   `python3 .claude/skills/drama-das-frutas/scripts/montar_video.py producoes/<episodio>/montagem.json`
5. **Conferência:** extraia 3 frames com `ffmpeg -ss <t> -frames:v 1` e olhe. Verifique se a legenda está visível, se o formato é 1080x1920 e se a duração total está certa. Grave `final` em `producao.json`.
