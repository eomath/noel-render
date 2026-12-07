# Servidor de montagem — Carta Mágica do Noel

## Subir no Railway
1. railway.app → New Project → Deploy from GitHub (ou "Empty project" + upload desta pasta).
2. Variáveis (Settings → Variables):
   - RENDER_SECRET = mesma senha do secret RENDER_SECRET no Lovable
   - PUBLIC_URL = endereço público que o Railway der (ex.: https://noel-render.up.railway.app)
   - BASE_VIDEO_URL = link do vídeo base definitivo (MP4 720x1280)
3. Settings → Networking → Generate Domain.
4. No Lovable (Secrets): RENDER_SERVER_URL = o mesmo PUBLIC_URL.

## Ajustes
Tempos e posições do nome, cidade, selo e foto ficam em config.json.
