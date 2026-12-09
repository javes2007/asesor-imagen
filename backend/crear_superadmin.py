"""Uso: python crear_superadmin.py correo@mail.com "ClaveLarga123" "Tu Nombre"  -> imprime QR para tu app autenticadora (Google Authenticator, Authy...)"""
import sys, bcrypt, pyotp
from dotenv import load_dotenv; load_dotenv()
from app import q
if len(sys.argv) < 3 or len(sys.argv[2]) < 10: sys.exit(__doc__)
correo, clave = sys.argv[1], sys.argv[2]; nombre = sys.argv[3] if len(sys.argv) > 3 else "Superadmin"
sec = pyotp.random_base32()
q("INSERT INTO admins(nombre,correo,clave_hash,totp_secret,rol) VALUES(%s,%s,%s,%s,'superadmin')", (nombre, correo, bcrypt.hashpw(clave.encode(), bcrypt.gensalt()).decode(), sec), escribe=True)
uri = pyotp.TOTP(sec).provisioning_uri(name=correo, issuer_name="Asesor de Imagen")
print("Superadmin creado. Escanea este QR en tu app autenticadora (o escribe la clave a mano):", sec)
try:
    import qrcode; qr = qrcode.QRCode(); qr.add_data(uri); qr.print_ascii(invert=True)
except Exception: print(uri)
