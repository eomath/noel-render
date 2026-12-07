"""Servidor de montagem (Railway). Só usa a biblioteca padrão do Python + ffmpeg.

POST /render   (Authorization: Bearer RENDER_SECRET)
  {order_id, child_index, nome, idade, cidade, name_audio_url, photo_url|null, callback_url}
  -> responde 202 na hora e monta em segundo plano.
Ao terminar, faz POST em callback_url (mesmo Bearer):
  {order_id, child_index, video_url}  ou  {order_id, child_index, error}
GET /files/<arquivo>.mp4  -> serve o MP4 pronto por 24h (o site baixa e guarda no bucket).
GET /health -> ok
"""
import json, urllib.error, os, threading, time, traceback, urllib.request, uuid, hmac
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import render

SECRET = os.environ.get("RENDER_SECRET", "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")  # ex.: https://noel-render.up.railway.app
BASE_URL = os.environ.get("BASE_VIDEO_URL") or render.CFG.get("base_video_url", "")
OUT = os.environ.get("OUT_DIR", "/tmp/noel_out")
os.makedirs(OUT, exist_ok=True)
BASE_LOCAL = os.path.join(OUT, "_base.mp4")
fila = threading.Semaphore(int(os.environ.get("CONCORRENCIA", "2")))


def base_video():
    embutido = os.path.join(os.path.dirname(os.path.abspath(__file__)), "base.mp4")
    if os.path.exists(embutido):
        return embutido
    if not os.path.exists(BASE_LOCAL):
        if not BASE_URL:
            raise RuntimeError("BASE_VIDEO_URL não configurado")
        render.baixar(BASE_URL, BASE_LOCAL)
    return BASE_LOCAL


def avisar(url, dados):
    req = urllib.request.Request(url, data=json.dumps(dados).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {SECRET}"})
    for tentativa in range(3):
        try:
            r = urllib.request.urlopen(req, timeout=30)
            print("callback ok", r.status, r.read()[:300], flush=True)
            return
        except urllib.error.HTTPError as e:
            print("callback HTTP", e.code, e.read()[:500], flush=True)
            time.sleep(3 * (tentativa + 1))
        except Exception as e:
            print("callback erro", repr(e), flush=True)
            time.sleep(3 * (tentativa + 1))


def trabalhar(job):
    print("job recebido", job.get("order_id"), job.get("child_index"), flush=True)
    with fila:
        res = {"order_id": job["order_id"], "child_index": job.get("child_index", 0)}
        tmp = os.path.join(OUT, uuid.uuid4().hex)
        os.makedirs(tmp)
        try:
            audio = render.baixar(job["name_audio_url"], os.path.join(tmp, "nome.mp3"))
            foto = render.baixar(job["photo_url"], os.path.join(tmp, "foto.jpg")) if job.get("photo_url") else None
            nome_arq = f"{uuid.uuid4().hex}.mp4"
            render.montar({"base": base_video(), "nome": job["nome"], "idade": job.get("idade"),
                           "cidade": job.get("cidade"), "name_audio": audio, "photo": foto},
                          os.path.join(OUT, nome_arq))
            res["video_url"] = f"{PUBLIC_URL}/files/{nome_arq}"
        except Exception as e:
            traceback.print_exc()
            res["error"] = str(e)[:500]
        finally:
            for f in os.listdir(tmp):
                os.remove(os.path.join(tmp, f))
            os.rmdir(tmp)
        print("render fim", res, flush=True)
        avisar(job["callback_url"], res)


def limpar():
    while True:
        agora = time.time()
        for f in os.listdir(OUT):
            p = os.path.join(OUT, f)
            if f.endswith(".mp4") and not f.startswith("_") and agora - os.path.getmtime(p) > 86400:
                os.remove(p)
        time.sleep(3600)


class H(BaseHTTPRequestHandler):
    def _r(self, code, body=b"", ctype="application/json"):
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self._r(200, b'{"ok":true}')
        if self.path.startswith("/files/"):
            nome = os.path.basename(self.path)
            p = os.path.join(OUT, nome)
            if nome.endswith(".mp4") and not nome.startswith("_") and os.path.exists(p):
                return self._r(200, open(p, "rb").read(), "video/mp4")
        self._r(404, b'{"error":"not found"}')

    def do_POST(self):
        if self.path != "/render":
            return self._r(404)
        auth = self.headers.get("Authorization", "")
        if not SECRET or not hmac.compare_digest(auth, f"Bearer {SECRET}"):
            return self._r(401, b'{"error":"unauthorized"}')
        try:
            job = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            for k in ("order_id", "nome", "name_audio_url", "callback_url"):
                assert job.get(k), f"faltou {k}"
        except Exception as e:
            return self._r(400, json.dumps({"error": str(e)}).encode())
        threading.Thread(target=trabalhar, args=(job,), daemon=True).start()
        self._r(202, b'{"accepted":true}')

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    threading.Thread(target=limpar, daemon=True).start()
    porta = int(os.environ.get("PORT", "8080"))
    print(f"render server na porta {porta}")
    ThreadingHTTPServer(("0.0.0.0", porta), H).serve_forever()
