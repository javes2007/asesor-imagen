"""Pruebas de ataque contra TU propio backend para encontrar vulnerabilidades. Úsalo solo en tu servidor.
Uso:  python tests/ataque.py http://localhost:5000 [--token TOKEN_USUARIO] [--admin TOKEN_ADMIN]
(TOKEN_USUARIO: pestaña Red del navegador > cabecera Authorization de /api/analizar. TOKEN_ADMIN: sessionStorage 'adm_tok' en /admin/)"""
import argparse, io, sys, time
import requests
p = argparse.ArgumentParser(); p.add_argument("url"); p.add_argument("--token", default=""); p.add_argument("--admin", default="")
a = p.parse_args(); U = a.url.rstrip("/"); res = []
def t(nombre, ok, detalle=""):
    res.append(ok); print(("  PASS " if ok else "  FALLA"), nombre, ("— " + detalle) if detalle else "")
def R(m, ruta, **k):
    try: return requests.request(m, U + ruta, timeout=20, **k)
    except Exception as ex: print("  ERROR de conexión:", ex); sys.exit(1)
H = lambda tk: {"Authorization": "Bearer " + tk}
SQLI = ["' OR '1'='1", "admin'--", "' UNION SELECT 1,2,3--", "'; DROP TABLE admins;--", "\" OR \"\"=\""]
XSS = ['<script>alert(1)</script>', '"><img src=x onerror=alert(1)>', "javascript:alert(1)"]

print("\n[1] Cabeceras de seguridad")
h = R("GET", "/api/salud").headers
for c in ("X-Content-Type-Options", "X-Frame-Options", "Content-Security-Policy", "Strict-Transport-Security"): t(c, c in h)
t("No expone versión del servidor", "Werkzeug" not in h.get("Server", "") and "Python" not in h.get("Server", ""), h.get("Server", ""))

print("\n[2] Rutas protegidas sin sesión")
for m, r in (("POST", "/api/analizar"), ("POST", "/api/perfil"), ("GET", "/api/admin/metricas"), ("GET", "/api/admin/solicitudes"), ("POST", "/api/admin/css"), ("POST", "/api/admin/diseno"), ("POST", "/api/admin/equipo_crear")):
    t(f"{m} {r} → 401", R(m, r).status_code == 401)
for tk in ("abc", "L.falso", "eyJhbGciOiJub25lIn0.e30.", "../../etc/passwd"):
    t(f"Token falso {tk[:14]}", R("GET", "/api/admin/me", headers=H(tk)).status_code == 401 and R("POST", "/api/perfil", headers=H(tk), json={}).status_code == 401)

print("\n[3] Inyección SQL")
for s in SQLI:
    r1 = R("POST", "/api/admin/login", json={"correo": s, "clave": s, "codigo": "000000"}); r2 = R("POST", "/api/local/login", json={"correo": s, "clave": s})
    t(f"Login admin/local con {s[:18]!r}", r1.status_code in (401, 429) and r2.status_code in (401, 422, 429) and "SQL" not in r1.text + r2.text, f"{r1.status_code}/{r2.status_code}")

print("\n[4] XSS y entradas hostiles (no deben dar error 500)")
for x in XSS:
    r = R("POST", "/api/solicitud", json={"tipo": x, "mensaje": x * 3, "correo": "a@b.co", "nombre": x}); t(f"Solicitud con {x[:22]!r}", r.status_code < 500, str(r.status_code))
t("JSON roto", R("POST", "/api/solicitud", data="{no es json", headers={"Content-Type": "application/json"}).status_code < 500)
t("Mensaje gigante rechazado", R("POST", "/api/solicitud", json={"mensaje": "x" * 5_000_000, "correo": "a@b.co"}).status_code in (413, 422, 400))

print("\n[5] CORS")
r = R("OPTIONS", "/api/diseno", headers={"Origin": "https://sitio-malicioso.example", "Access-Control-Request-Method": "GET"})
t("Origen no autorizado no recibe permiso", r.headers.get("Access-Control-Allow-Origin") not in ("*", "https://sitio-malicioso.example"), str(r.headers.get("Access-Control-Allow-Origin")))

print("\n[6] Fuerza bruta (login admin: debe bloquear con 429)")
cods = [R("POST", "/api/admin/login", json={"correo": "x@x.co", "clave": "mala" + str(i), "codigo": "123456"}).status_code for i in range(14)]
t("Bloqueo tras varios intentos", 429 in cods, str(cods[-4:]))

print("\n[7] Recorrido de rutas")
for r in ("/../../etc/passwd", "/.env", "/database.sql", "/app.py", "/api/../app.py"):
    t(f"GET {r} no filtra archivos", R("GET", r).status_code in (404, 400, 405) and "SECRET_KEY" not in R("GET", r).text)

if a.token:
    print("\n[8] Subida de archivos (con sesión de usuario)")
    f = lambda nombre, data, tipo: R("POST", "/api/analizar", headers=H(a.token), files={"foto": (nombre, data, tipo)}, data={"ciudad": "Bogotá", "genero": "hombre"})
    t("Archivo de texto disfrazado de .jpg", f("x.jpg", b"esto no es una imagen", "image/jpeg").status_code == 400)
    t("Script PHP disfrazado", f("x.php.jpg", b"<?php system($_GET['c']); ?>", "image/jpeg").status_code == 400)
    t("Archivo de 7 MB rechazado", f("g.jpg", b"0" * 7_000_000, "image/jpeg").status_code == 413)
    t("Género inválido", R("POST", "/api/analizar", headers=H(a.token), data={"ciudad": "x", "genero": "<script>"}).status_code == 400)
if a.admin:
    print("\n[9] Inyección de CSS (con sesión de admin)")
    for c in ("@import 'https://evil.example/x.css';", "body{background:url(https://evil.example/p.png)}", "a{width:expression(alert(1))}", "</style><script>alert(1)</script>", "body{content:'\\41'}", "x" * 30000):
        t(f"CSS hostil {c[:30]!r}", R("POST", "/api/admin/css", headers=H(a.admin), json={"css": c}).status_code == 422)
    t("CSS normal sí se acepta", R("POST", "/api/admin/css", headers=H(a.admin), json={"css": ".btn{border-radius:6px}"}).status_code == 200)
    t("Layout fuera de rango rechazado", R("POST", "/api/admin/diseno", headers=H(a.admin), json={"bp": "pc", "layout": {"logo": {"x": 99999, "y": 0}}}).status_code == 422)
    t("Layout con id malicioso rechazado", R("POST", "/api/admin/diseno", headers=H(a.admin), json={"bp": "pc", "layout": {"a'b<script>": {"x": 1, "y": 1}}}).status_code == 422)

print(f"\nResultado: {sum(res)}/{len(res)} pruebas superadas")
sys.exit(0 if all(res) else 1)
