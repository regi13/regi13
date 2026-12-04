# Resultado do teste de pipeline — 2026-12-04

| Etapa | Resultado |
|---|---|
| Geração de imagem (gpt-image-2.5-sunburst) | ✅ Funciona. ~190 créditos por imagem. Exige `aspect_ratio: 9:16` no parâmetro do nó (o prompt não basta) |
| Animação (imagem → vídeo) no ElevenLabs | ❌ Bloqueada: "video generation needs a paid plan" |
| Download automático para `assets/` | ⚠️ Bloqueado pela permissão automática da sessão; baixar pelo flow |

Flow: https://elevenlabs.io/app/flows/76psVB9ZH1CfaUqbL3wo

## Prompt de animação (para usar no Kling / Hailuo / Veo com a imagem 9:16)
> The banana man slowly raises his spotted forearm closer to his face, his eyes widen in shock and his lower lip trembles; subtle breathing; the camera slowly pushes in toward his face; cold hospital light flickers slightly. 5 seconds, realistic motion, no morphing, keep the banana peel skin texture.
