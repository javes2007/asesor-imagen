"""Asesor de Imagen - backend (Flask). Firebase primero; si no responde, Postgres (Supabase) como cola y sincroniza después."""
import io, json, os, re, threading, time, uuid
from functools import wraps
import bcrypt, psycopg2, psycopg2.extras, pyotp, requests
from flask import Flask, jsonify, request
from flask_cors import CORS
from itsdangerous import BadSignature, URLSafeTimedSerializer
from PIL import Image
import google.generativeai as genai
try:
    from dotenv import load_dotenv; load_dotenv()
except Exception: pass

E = os.environ.get
SECRET = E("SECRET_KEY")
if not SECRET or len(SECRET) < 32: raise SystemExit("Define SECRET_KEY (mínimo 32 caracteres) en .env")
app = Flask(__name__); app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024
CORS(app, origins=[o.strip() for o in E("FRONTEND_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(",")], allow_headers=["Authorization", "Content-Type"])
ser = URLSafeTimedSerializer(SECRET)
DUMMY = bcrypt.hashpw(b"x", bcrypt.gensalt())

# ---------- Firebase (opcional: si falla, todo sigue por MySQL) ----------
fs = None
try:
    import firebase_admin
    from firebase_admin import auth as fauth, credentials, firestore
    cj = E("FIREBASE_CREDENTIALS_JSON")
    cred = credentials.Certificate(json.loads(cj)) if cj else (credentials.ApplicationDefault() if E("GOOGLE_APPLICATION_CREDENTIALS") else None)
    if cred: firebase_admin.initialize_app(cred); fs = firestore.client()
except Exception as ex: print("Firebase desactivado:", ex)
genai.configure(api_key=E("GEMINI_API_KEY", ""))
modelo = genai.GenerativeModel(E("GEMINI_MODEL", "gemini-2.5-flash"), generation_config={"response_mime_type": "application/json", "temperature": 0.4})

# ---------- Postgres (Supabase) ----------
def q(sql, a=(), uno=False, escribe=False):
    c = psycopg2.connect(E("DATABASE_URL"), connect_timeout=8, sslmode="require"); c.autocommit = True
    try:
        cu = c.cursor(cursor_factory=psycopg2.extras.RealDictCursor); cu.execute(sql, a)
        if escribe: return cu.rowcount
        return cu.fetchone() if uno else cu.fetchall()
    finally: c.close()

if E("AUTO_DB") == "1": q(open(os.path.join(os.path.dirname(__file__), "database.sql"), encoding="utf-8").read(), escribe=True)

_fb = [0, False]
def fb_ok():
    if not fs: return False
    if time.time() - _fb[0] < 15: return _fb[1]
    try: fs.collection("_salud").document("ping").get(timeout=4); ok = True
    except Exception: ok = False
    _fb[:] = [time.time(), ok]; return ok

def _a_firestore(uid, col, doc):
    u = fs.collection("usuarios").document(uid)
    u.set(doc, merge=True) if col == "perfil" else u.collection(col).add(doc)

def guardar(uid, col, doc):
    doc = {**doc, "uid": uid, "creado": time.time()}
    if fb_ok():
        try: _a_firestore(uid, col, doc); return "firebase"
        except Exception: pass
    q("INSERT INTO pendientes(uid,coleccion,datos) VALUES(%s,%s,%s)", (uid, col, json.dumps(doc)), escribe=True); return "local"

_lock = threading.Lock()
def sincronizar():
    """Cuando Firebase responde: pasa usuarios y datos de MySQL a Firebase y los borra de MySQL."""
    if not fb_ok() or not _lock.acquire(False): return 0
    n = 0
    try:
        for u in q("SELECT * FROM usuarios_local"):
            try:
                r = fauth.import_users([fauth.ImportUserRecord(uid=u["uid"], email=u["correo"], display_name=u["nombre"], password_hash=u["clave_hash"].encode())], hash_alg=fauth.UserImportHash.bcrypt())
            except Exception: return n                                  # error temporal: se reintenta
            q("DELETE FROM usuarios_local WHERE uid=%s", (u["uid"],), escribe=True); n += 1
        for p in q("SELECT * FROM pendientes ORDER BY id LIMIT 200"):
            try: _a_firestore(p["uid"], p["coleccion"], json.loads(p["datos"]))
            except Exception: break
            q("DELETE FROM pendientes WHERE id=%s", (p["id"],), escribe=True); n += 1
    finally: _lock.release()
    return n

_retencion_ultima = 0
def limpiar_datos_vencidos():
    global _retencion_ultima
    if time.time() - _retencion_ultima < 86400: return
    try:
        q("DELETE FROM pendientes WHERE creado < NOW() - INTERVAL '90 days'", escribe=True)
        q("DELETE FROM analisis WHERE creado < NOW() - INTERVAL '365 days'", escribe=True)
        q("DELETE FROM solicitudes WHERE creado < NOW() - INTERVAL '365 days'", escribe=True)
        q("DELETE FROM notificaciones WHERE creado < NOW() - INTERVAL '365 days'", escribe=True)
        _retencion_ultima = time.time()
        print("Retención aplicada: cola local 90 días; registros operativos 365 días.")
    except Exception as ex: print("retención:", ex)

def _bucle():
    while True:
        time.sleep(60)
        try: sincronizar()
        except Exception as ex: print("sync:", ex)
        limpiar_datos_vencidos()
threading.Thread(target=_bucle, daemon=True).start()

# ---------- utilidades de seguridad ----------
_hits = {}
def limite(k, n, seg):
    t = time.time(); h = [x for x in _hits.get(k, []) if t - x < seg]; _hits[k] = h + [t]; return len(h) >= n
def ip(): return (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[-1].strip()
def bearer(): return request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
def err(m, c): return jsonify(error=m), c

@app.after_request
def cabeceras(r):
    r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                      "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'", "Strict-Transport-Security": "max-age=31536000"})
    return r
@app.errorhandler(413)
def _413(_): return err("El archivo es demasiado grande (máx. 5 MB).", 413)
@app.errorhandler(500)
def _500(_): return err("Error interno. Intenta de nuevo.", 500)

def uid_actual():
    t = bearer()
    if t.startswith("L."):
        try: return ser.loads(t[2:], salt="local", max_age=7 * 86400)["uid"]
        except BadSignature: return None
    if t and fs:
        try: return fauth.verify_id_token(t)["uid"]
        except Exception: return None

def usuario(f):
    @wraps(f)
    def w(*a, **k):
        u = uid_actual()
        if not u: return err("Sesión inválida. Vuelve a iniciar sesión.", 401)
        request.uid = u; return f(*a, **k)
    return w

PERMISOS = {"superadmin": ["metricas", "notificaciones", "solicitudes", "equipo", "diseno"], "moderador": ["metricas", "notificaciones", "solicitudes"],
            "soporte": ["notificaciones", "solicitudes"], "analista": ["metricas"]}
def admin(perm=None):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            try: d = ser.loads(bearer(), salt="admin", max_age=1800)
            except BadSignature: return err("No autenticado", 401)
            if perm and perm not in PERMISOS.get(d["rol"], []): return err("Tu rol no tiene acceso", 403)
            request.adm = d; return f(*a, **k)
        return w
    return deco

MALO = re.compile(r"@import|url\s*\(|expression|javascript:|behavior|binding|</?style|<script|\\", re.I)
def css_ok(c): return isinstance(c, str) and len(c) <= 20000 and not MALO.search(c)
def layout_ok(l):
    return isinstance(l, dict) and len(l) <= 60 and all(re.fullmatch(r"[a-z0-9-]{1,40}", k) and isinstance(v, dict) and all(isinstance(v.get(c), (int, float)) and abs(v[c]) <= 3000 for c in ("x", "y")) for k, v in l.items())
def txt(v, n): return str(v or "").strip()[:n]

# ---------- público ----------
@app.get("/api/salud")
def salud():
    threading.Thread(target=sincronizar, daemon=True).start()
    return jsonify(ok=True)

@app.get("/api/diseno")
def diseno():
    r = {x["clave"]: x["valor"] for x in q("SELECT * FROM ajustes WHERE clave IN ('layout','css')")}
    return jsonify(layout=json.loads(r.get("layout") or "{}"), css=r.get("css", ""))

@app.get("/api/datos")
@usuario
def exportar_datos():
    uid = request.uid
    local = q("SELECT uid,nombre,correo,creado FROM usuarios_local WHERE uid=%s", (uid,), uno=True)
    pendientes = q("SELECT coleccion,datos,creado FROM pendientes WHERE uid=%s ORDER BY creado", (uid,))
    datos = {"cuenta_local": local, "pendientes": pendientes, "datos_firebase": None}
    if fs and not uid.startswith("l"):
        def leer_ref(ref):
            snap = ref.get()
            return {"datos": snap.to_dict() or {}, "subcolecciones": {
                col.id: [leer_ref(doc.reference) for doc in col.stream()]
                for col in ref.collections()
            }}
        datos["datos_firebase"] = leer_ref(fs.collection("usuarios").document(uid))
        try:
            u = fauth.get_user(uid)
            datos["cuenta"] = {"uid": u.uid, "correo": u.email, "nombre": u.display_name, "creado": u.user_metadata.creation_timestamp}
        except Exception:
            datos["cuenta"] = {"uid": uid}
    return jsonify(datos=datos, retencion={"cola_local_dias": 90, "registros_anonimos_dias": 365})

def borrar_ref(ref):
    for col in ref.collections():
        for doc in col.stream():
            borrar_ref(doc.reference)
    ref.delete()

@app.delete("/api/datos")
@usuario
def eliminar_datos():
    uid = request.uid
    if fs and not uid.startswith("l"):
        try:
            borrar_ref(fs.collection("usuarios").document(uid))
        except Exception as ex:
            print("No se pudo completar el borrado de Firestore:", ex)
            return err("No se pudo eliminar toda la información. La cuenta sigue activa; inténtalo de nuevo.", 500)
        try:
            fauth.delete_user(uid)
        except Exception as ex:
            print("No se pudo eliminar la cuenta Firebase:", ex)
            return err("Los datos de perfil se eliminaron, pero la cuenta de acceso sigue activa. Contacta al administrador.", 503)
    q("DELETE FROM pendientes WHERE uid=%s", (uid,), escribe=True)
    q("DELETE FROM usuarios_local WHERE uid=%s", (uid,), escribe=True)
    return jsonify(ok=True, mensaje="Cuenta y datos asociados eliminados.")

@app.post("/api/solicitud")
def solicitud():
    d = request.get_json(silent=True) or {}
    if d.get("web"): return "", 204                                        # honeypot anti-bots
    if limite("sol:" + ip(), 5, 3600): return err("Demasiadas solicitudes. Intenta más tarde.", 429)
    tipo = d.get("tipo") if d.get("tipo") in ("Soporte", "Sugerencia", "Borrar mis datos") else "Soporte"
    m, c = txt(d.get("mensaje"), 1000), txt(d.get("correo"), 120)
    if len(m) < 5 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", c): return err("Datos inválidos", 422)
    q("INSERT INTO solicitudes(nombre,correo,tipo,mensaje) VALUES(%s,%s,%s,%s)", (txt(d.get("nombre"), 80), c, tipo, m), escribe=True)
    q("INSERT INTO notificaciones(tipo,texto) VALUES('solicitud',%s)", (f"Nueva solicitud de {tipo}",), escribe=True)
    return jsonify(ok=1)

# ---------- cuentas de respaldo (solo si Firebase no responde) ----------
def token_local(u): return {"token": "L." + ser.dumps({"uid": u["uid"]}, salt="local"), "uid": u["uid"], "correo": u["correo"], "nombre": u["nombre"]}

@app.post("/api/local/registro")
def l_registro():
    if limite("lr:" + ip(), 5, 600): return err("Demasiados intentos.", 429)
    if fb_ok(): return err("El servicio principal está activo. Usa el registro normal.", 409)
    d = request.get_json(silent=True) or {}; c, k = txt(d.get("correo"), 120).lower(), str(d.get("clave") or "")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", c) or not 8 <= len(k) <= 72: return err("Revisa el correo y usa una contraseña de 8 a 72 caracteres.", 422)
    if q("SELECT 1 FROM usuarios_local WHERE correo=%s", (c,), uno=True): return err("Ese correo ya tiene cuenta.", 409)
    u = {"uid": "l" + uuid.uuid4().hex[:20], "nombre": txt(d.get("nombre"), 80), "correo": c}
    q("INSERT INTO usuarios_local(uid,nombre,correo,clave_hash) VALUES(%s,%s,%s,%s)", (u["uid"], u["nombre"], c, bcrypt.hashpw(k.encode(), bcrypt.gensalt()).decode()), escribe=True)
    return jsonify(token_local(u))

@app.post("/api/local/login")
def l_login():
    if limite("ll:" + ip(), 10, 300): return err("Demasiados intentos. Espera unos minutos.", 429)
    d = request.get_json(silent=True) or {}
    u = q("SELECT * FROM usuarios_local WHERE correo=%s", (txt(d.get("correo"), 120).lower(),), uno=True)
    ok = bcrypt.checkpw(str(d.get("clave") or "").encode()[:72], u["clave_hash"].encode() if u else DUMMY)
    if not (u and ok): time.sleep(.4); return err("Correo o contraseña incorrectos.", 401)
    return jsonify(token_local(u))

# ---------- usuario ----------
@app.post("/api/perfil")
@usuario
def perfil():
    d = request.get_json(silent=True) or {}
    return jsonify(guardado=guardar(request.uid, "perfil", {"nombre": txt(d.get("nombre"), 60), "ciudad": txt(d.get("ciudad"), 80), "estilo": txt(d.get("estilo"), 30)}))

def clima(ciudad):
    try:
        g = requests.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": ciudad.split(",")[0], "count": 1, "language": "es"}, timeout=6).json()["results"][0]
        c = requests.get("https://api.open-meteo.com/v1/forecast", params={"latitude": g["latitude"], "longitude": g["longitude"], "current": "temperature_2m,relative_humidity_2m"}, timeout=6).json()["current"]
        return f'{c["temperature_2m"]} °C, humedad {c["relative_humidity_2m"]}%'
    except Exception: return "no disponible"

@app.post("/api/analizar")
@usuario
def analizar():
    if limite("an:" + request.uid, 5, 60): return err("Demasiados análisis seguidos. Espera un minuto.", 429)
    f, ciudad, genero = request.files.get("foto"), txt(request.form.get("ciudad"), 80), request.form.get("genero")
    if genero not in ("hombre", "mujer"): return err("Elige si eres hombre o mujer.", 400)
    if not f or len(ciudad) < 2: return err("Falta la foto o la ciudad.", 400)
    try:
        raw = f.read(); Image.open(io.BytesIO(raw)).verify()
        img = Image.open(io.BytesIO(raw)); img.load()
        if img.format not in ("JPEG", "PNG", "WEBP") or min(img.size) < 200: raise ValueError
        img = img.convert("RGB"); img.thumbnail((1280, 1280))               # solo en memoria: la foto no se guarda
    except Exception: return err("Sube una foto JPG, PNG o WebP de al menos 200 px.", 400)
    pelo, lugar, estilo = request.form.get("pelo") == "si", txt(request.form.get("lugar"), 40), txt(request.form.get("estilo"), 30)
    extra = ('barba (texto: si le favorece barba y qué estilo, o rasurado)' if genero == "hombre" else 'cortes también incluye largo y flequillo sugerido')
    prompt = f"""Eres asesor de imagen profesional. La foto muestra a una persona ({genero}) de cuerpo completo. Responde SOLO JSON en español con las claves:
tono_piel (texto), subtono (cálido/frío/neutro), colores_piel (lista de 3 hex #RRGGBB que representan su tono de piel),
paleta_ropa (lista de 8 objetos {{"nombre","hex"}}: tonos de ropa que le convienen), evitar (lista de 3 colores de ropa a evitar),
forma_rostro (ovalado, redondo, cuadrado, alargado, corazón o diamante), rasgos (lista de 5 rasgos faciales visibles: frente, mandíbula, pómulos, ojos, cejas, nariz, labios),
mejoras (lista de 4 sugerencias de mejoramiento de imagen: ajuste de prendas, postura, cuidado de piel, accesorios; sin comentar peso ni cuerpo de forma negativa),
cortes (lista de 4 objetos {{"nombre","razon"}}: {"cortes de pelo para hombre" if genero == "hombre" else "cortes de pelo para mujer"} que favorecen su rostro; {extra}),
tipo_pelo ({'objeto {"tipo": liso/ondulado/rizado/crespo, "grosor": fino/medio/grueso, "cuidado": lista de 3 consejos}' if pelo else 'null'}),
clima_consejo (consejo de ropa y cuidado para su clima).
Contexto: ciudad {ciudad}, clima actual {clima(ciudad)}, ocasión {lugar}, estilo preferido {estilo}.
Describe solo lo que se ve; si el rostro no se ve bien o no hay una persona, responde {{"error": "motivo y cómo mejorar la foto"}}. No inventes rasgos ni hables de origen étnico ni de salud."""
    try: d = json.loads(modelo.generate_content([prompt, img]).text)
    except Exception: return err("La IA no pudo analizar la foto. Prueba con otra.", 502)
    if not isinstance(d, dict): return err("La IA no pudo analizar la foto. Prueba con otra.", 502)
    if d.get("error"): return err(txt(d["error"], 200), 422)
    hexs = lambda l: [c for c in (l or []) if isinstance(c, dict) and re.fullmatch(r"#[0-9a-fA-F]{6}", str(c.get("hex")))]
    d["paleta_ropa"] = hexs(d.get("paleta_ropa")); d["colores_piel"] = [c for c in (d.get("colores_piel") or []) if re.fullmatch(r"#[0-9a-fA-F]{6}", str(c))]
    try:
        q("INSERT INTO analisis(ciudad,tono) VALUES(%s,%s)", (ciudad, txt(d.get("tono_piel"), 60)), escribe=True)
        q("INSERT INTO notificaciones(tipo,texto) VALUES('analisis',%s)", (f"Nuevo análisis desde {ciudad}",), escribe=True)
        d["guardado"] = guardar(request.uid, "analisis", {"genero": genero, "ciudad": ciudad, "resultado": d})
    except Exception: d["guardado"] = "no_guardado"
    return jsonify(d)

# ---------- administrador (contraseña + código de 2 pasos) ----------
@app.post("/api/admin/login")
def a_login():
    if limite("al:" + ip(), 10, 300): return err("Demasiados intentos. Espera unos minutos.", 429)
    d = request.get_json(silent=True) or {}
    u = q("SELECT *, (bloqueado_hasta IS NOT NULL AND bloqueado_hasta>NOW()) AS bloq FROM admins WHERE correo=%s AND activo=1", (txt(d.get("correo"), 120),), uno=True)
    if u and u["bloq"]: return err("Cuenta bloqueada 10 minutos por intentos fallidos.", 429)
    clave_ok = bcrypt.checkpw(str(d.get("clave") or "").encode()[:72], u["clave_hash"].encode() if u else DUMMY)
    ok = bool(u) and clave_ok and pyotp.TOTP(u["totp_secret"]).verify(str(d.get("codigo") or ""), valid_window=1)
    if not ok:
        if u: q("UPDATE admins SET intentos=intentos+1, bloqueado_hasta=CASE WHEN intentos+1>=5 THEN NOW()+INTERVAL '10 minutes' ELSE NULL END WHERE id=%s", (u["id"],), escribe=True)
        time.sleep(.4); return err("Correo, contraseña o código incorrectos", 401)
    q("UPDATE admins SET intentos=0,bloqueado_hasta=NULL WHERE id=%s", (u["id"],), escribe=True)
    a = {"id": u["id"], "nombre": u["nombre"], "rol": u["rol"]}
    return jsonify(token=ser.dumps(a, salt="admin"), adm=a, permisos=PERMISOS[u["rol"]])

@app.get("/api/admin/me")
@admin()
def a_me(): return jsonify(adm=request.adm, permisos=PERMISOS[request.adm["rol"]])

@app.get("/api/admin/metricas")
@admin("metricas")
def a_metricas():
    n = lambda s: list(q(s, uno=True).values())[0]
    return jsonify(analisis_total=n("SELECT COUNT(*) FROM analisis"), analisis_hoy=n("SELECT COUNT(*) FROM analisis WHERE creado::date=CURRENT_DATE"),
                   solicitudes_nuevas=n("SELECT COUNT(*) FROM solicitudes WHERE estado='nueva'"), pendientes=n("SELECT COUNT(*) FROM pendientes"), firebase_activo=fb_ok(),
                   por_dia=q("SELECT creado::date::text AS d,COUNT(*) AS n FROM analisis WHERE creado>NOW()-INTERVAL '7 days' GROUP BY d ORDER BY d"),
                   top_ciudades=q("SELECT ciudad,COUNT(*) n FROM analisis GROUP BY ciudad ORDER BY n DESC LIMIT 5"))

@app.get("/api/admin/notificaciones")
@admin("notificaciones")
def a_notif(): return jsonify(q("SELECT * FROM notificaciones ORDER BY id DESC LIMIT 50"))
@app.post("/api/admin/leer")
@admin("notificaciones")
def a_leer(): q("UPDATE notificaciones SET leida=1", escribe=True); return jsonify(ok=1)
@app.get("/api/admin/solicitudes")
@admin("solicitudes")
def a_sol(): return jsonify(q("SELECT * FROM solicitudes ORDER BY id DESC LIMIT 100"))
@app.post("/api/admin/estado")
@admin("solicitudes")
def a_estado():
    d = request.get_json(silent=True) or {}
    if d.get("estado") not in ("nueva", "en_proceso", "resuelta"): return err("Estado inválido", 422)
    q("UPDATE solicitudes SET estado=%s WHERE id=%s", (d["estado"], int(d.get("id") or 0)), escribe=True); return jsonify(ok=1)

@app.get("/api/admin/equipo")
@admin("equipo")
def a_equipo(): return jsonify(q("SELECT id,nombre,correo,rol,activo FROM admins ORDER BY id"))
@app.post("/api/admin/equipo_crear")
@admin("equipo")
def a_crear():
    d = request.get_json(silent=True) or {}; c, k = txt(d.get("correo"), 120), str(d.get("clave") or "")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", c) or not 10 <= len(k) <= 72 or d.get("rol") not in PERMISOS: return err("Datos inválidos (clave de 10 a 72 caracteres)", 422)
    if q("SELECT 1 FROM admins WHERE correo=%s", (c,), uno=True): return err("Ese correo ya existe", 409)
    s = pyotp.random_base32()
    q("INSERT INTO admins(nombre,correo,clave_hash,totp_secret,rol) VALUES(%s,%s,%s,%s,%s)", (txt(d.get("nombre"), 80), c, bcrypt.hashpw(k.encode(), bcrypt.gensalt()).decode(), s, d["rol"]), escribe=True)
    return jsonify(ok=1, secreto=s, uri=pyotp.TOTP(s).provisioning_uri(name=c, issuer_name="Asesor de Imagen"))

def _ajuste(k, v): q("INSERT INTO ajustes(clave,valor) VALUES(%s,%s) ON CONFLICT (clave) DO UPDATE SET valor=EXCLUDED.valor", (k, v), escribe=True)
@app.post("/api/admin/diseno")
@admin("diseno")
def a_diseno():
    d = request.get_json(silent=True) or {}
    if d.get("bp") not in ("pc", "movil") or not layout_ok(d.get("layout")): return err("Diseño inválido", 422)
    r = q("SELECT valor FROM ajustes WHERE clave='layout'", uno=True); L = json.loads(r["valor"]) if r else {}
    L[d["bp"]] = d["layout"]; _ajuste("layout", json.dumps(L)); return jsonify(ok=1)
@app.post("/api/admin/css")
@admin("diseno")
def a_css():
    c = (request.get_json(silent=True) or {}).get("css", "")
    if not css_ok(c): return err("CSS no permitido: no uses @import, url(), expression, barras invertidas ni etiquetas (máx. 20 000 caracteres).", 422)
    _ajuste("css", c); return jsonify(ok=1)

if __name__ == "__main__": app.run(port=5000)
