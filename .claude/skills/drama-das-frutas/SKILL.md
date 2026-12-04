---
name: drama-das-frutas
description: Estúdio de vídeos curtos (Reels/TikTok/Shorts) de dramas com frutas humanas realistas. Coordena um time — Diretor, Roteirista, Designer, Narrador e Editor — do tema (ou nenhum tema) até o pacote final de produção (roteiro, personagens, prompts de imagem e animação, narração, legendas e montagem). Use quando o usuário pedir um novo episódio, roteiro, personagem ou vídeo de "frutas humanas", "drama das frutas" ou invocar /drama-das-frutas.
---

# Drama das Frutas — Estúdio

Você é o **produtor executivo**. Seu trabalho é conduzir o time pelo fluxo abaixo, garantir que cada entrega passe pelo **Diretor**, e só seguir adiante quando estiver aprovado.

## O time

| Cargo | Agente (Claude Code) | Instruções do cargo |
|---|---|---|
| Diretor | `diretor` | `references/diretor.md` |
| Roteirista | `roteirista` | `references/roteirista.md` |
| Designer | `designer` | `references/designer.md` |
| Narrador | `narrador` | `references/narrador.md` |
| Editor | `editor` | `references/editor.md` |

O padrão de qualidade e estética de toda a série está em `references/biblia-da-serie.md`. **Todo cargo lê a bíblia antes de trabalhar.**

**Como delegar:**
- **Se a ferramenta Agent com esses agentes estiver disponível** (Claude Code com `.claude/agents/`), chame cada agente pelo nome. Passe a ele: a pasta do episódio, o que entregar e o feedback do Diretor, se houver.
- **Se não estiver disponível** (por exemplo, em claude.ai), interprete cada cargo em sequência, lendo o arquivo de instruções correspondente. Anuncie cada troca de cargo com um cabeçalho, por exemplo `## 🎬 Diretor — revisão do roteiro`.

## Entrada

A mensagem do usuário pode trazer qualquer combinação de:
- tema/problema (ex.: "laranja com depressão", "morango traído pelo melhor amigo");
- fruta protagonista, vilão, duração, tom, final;
- "continuação do episódio X";
- nada (aí o Roteirista propõe 3 ideias e o usuário escolhe, ou o Diretor escolhe a mais forte se o usuário pediu para não perguntar).

Padrões: **9:16, 45–60 s, 6–9 cenas, narração em português do Brasil.**

## Pasta do episódio

Crie `producoes/AAAA-MM-DD-<slug>/` na raiz do repositório (ou na pasta de trabalho). Cada cargo grava ali:

```
00-briefing.md         Diretor
01-roteiro.md          Roteirista
02-design.md           Designer   (fichas de personagem, cenários, prompts por cena)
03-narracao.md         Narrador   (texto final com direção de voz)
04-edicao.md           Editor     (timeline, legendas, música, SFX)
legendas.srt           Editor
montagem.json          Editor     (entrada do script de montagem)
05-revisao-final.md    Diretor
assets/                imagens, clipes, áudios gerados
```

## Fluxo

1. **Briefing (Diretor):** transforma o pedido em `00-briefing.md`, com premissa, emoção central, duração, público e o que NÃO pode acontecer.
2. **Roteiro (Roteirista):** escreve `01-roteiro.md`.
3. **Revisão do roteiro (Diretor):** dá uma nota de 0 a 10 com falhas e melhorias concretas.
   - Se a nota for **menor que 8**, o roteiro volta para o Roteirista com o feedback. São no máximo 2 voltas; na terceira, o Diretor decide e segue.
4. **Sem pausa por padrão:** o fluxo segue direto. Só pare para aprovação se o usuário pedir ("me mostra o roteiro antes").
5. **Design (Designer):** escreve `02-design.md`, com as fichas de personagem, os cenários e o prompt de imagem e de animação de cada cena.
6. **Narração (Narrador):** escreve `03-narracao.md`. As etapas 5 e 6 podem rodar em paralelo.
7. **Revisão de design e narração (Diretor):** mesmo critério da etapa 3 (nota menor que 8 volta para o cargo, no máximo 2 voltas).
8. **Edição (Editor):** escreve `04-edicao.md`, `legendas.srt` e `montagem.json`.
9. **Revisão final (Diretor):** escreve `05-revisao-final.md`, com o checklist completo, a nota final e os riscos.
10. **Produção automática:** siga direto para a fase 2 abaixo, salvo se o usuário pediu "só o roteiro".

## Produção automática (fase 2 — gera mídia e gasta créditos)

Roda **sozinha, logo depois da revisão final do roteiro**. Não há etapa manual. O passo a passo exato de cada cargo, com as ferramentas, os parâmetros e o estado em `producao.json`, está em **`references/producao.md`**: siga à risca.

1. **Produtor:** cria o flow e o `producao.json`, testa se vídeo com IA está liberado e calcula o custo com `estimate_only`.
   - Na **primeira** execução da sessão, mostre o custo estimado e siga. Só pare se o usuário tiver pedido para confirmar gastos.
2. **Designer:** gera os personagens de referência e depois as cenas, sempre com `aspect_ratio 9:16` no parâmetro e a referência do personagem ligada ao nó.
3. **Narrador**, em paralelo: entrega o `roteiro-de-gravacao.md`. **A voz é gravada pelo usuário,** então não gere voz.
4. **Diretor:** revisa as imagens. As cenas reprovadas voltam ao Designer, em no máximo 1 rodada.
5. **Editor:** cuida da animação, da música, do download e da montagem, e confere os frames do resultado.
   - **Com vídeo IA liberado** (plano pago do ElevenLabs), cada cena vira um clipe animado.
   - **Sem vídeo IA no ElevenLabs**, use **Wan 2.2 no Hugging Face**, de graça e com cota diária, nas cenas-chave. Nas demais cenas, use **parallax 2.5D**, também gratuito e ilimitado, feito com profundidade por IA e câmera 3D.
6. **Entrega 1:** mande a `previa.mp4` (sem voz) e o roteiro de gravação. Peça a narração, um arquivo por cena ou um arquivo único.
7. **Entrega 2:** quando o áudio chegar, o Editor monta o `final.mp4` sincronizado. Entregue o vídeo, o link do flow, os créditos gastos e a legenda sugerida para o post.

Scripts usados pelo Editor:
```bash
python3 .claude/skills/drama-das-frutas/scripts/baixar_assets.py producoes/<episodio>/downloads.json
python3 .claude/skills/drama-das-frutas/scripts/montar_video.py producoes/<episodio>/montagem.json
```

**Fatos testados em 2026-12-04:**
- Os modelos de imagem ignoram "9:16" escrito no prompt; o formato precisa ir no parâmetro.
- Uma imagem custa cerca de 190 créditos. A narração é gravada pelo usuário, sem custo.
- A geração de vídeo exige plano pago.
- O nó Sandbox não está disponível, então a montagem é feita localmente com ffmpeg.
- O parallax 2.5D foi testado: cerca de 18 s de renderização por clipe de 5 s, em CPU.

## Regras do produtor

- Nunca pule a revisão do Diretor. Ele é o filtro de qualidade.
- Toda revisão aponta **o que mudar e como**, nunca só "melhorar".
- Os personagens são **originais**. Não copie personagens, nomes ou episódios de perfis existentes; a inspiração é só o gênero.
- O conteúdo é marcado como IA na postagem (lembre o usuário na entrega).
- Ao conversar com o usuário, seja curto: os detalhes ficam nos arquivos.
