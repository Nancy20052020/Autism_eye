import os
import ssl
from pathlib import Path
from secrets import token_hex


ON_VERCEL = os.environ.get('VERCEL') == '1'
DATA_DIR = Path(__file__).resolve().parent / 'instance'
SQLITE_PATH = None
if not ON_VERCEL and not os.environ.get('DB_HOST'):
    SQLITE_PATH = Path(os.environ.get('SQLITE_PATH') or DATA_DIR / 'autism_eye.sqlite3')

db_config = {
    'host': os.environ.get('DB_HOST', 'localhost'),
    'user': os.environ.get('DB_USER', 'root'),
    'port': int(os.environ.get('DB_PORT') or '3306'),
    'password': os.environ.get('DB_PASSWORD', ''),
    'database': os.environ.get('DB_NAME', 'autism_detection'),
}

if os.environ.get('DB_SSL_VERIFY', str(ON_VERCEL)).lower() == 'true':
    db_config.update(
        ssl_ca=os.environ.get('DB_SSL_CA') or ssl.get_default_verify_paths().cafile,
        ssl_verify_cert=True,
        ssl_verify_identity=True,
    )

def get_local_secret_key():
    DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    key_file = DATA_DIR / 'session.key'
    try:
        descriptor = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w', encoding='ascii') as stream:
            stream.write(token_hex(32))
    except FileExistsError:
        pass

    key = key_file.read_text(encoding='ascii').strip()
    if not key:
        raise RuntimeError(f'The session key file is empty: {key_file}')
    return key


SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY and not ON_VERCEL:
    SECRET_KEY = get_local_secret_key()

MAIL_SERVER = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
MAIL_PORT = int(os.environ.get('MAIL_PORT') or '587')
MAIL_USERNAME = os.environ.get('MAIL_USERNAME', '')
MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD', '')
MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'true').lower() == 'true'
MAIL_USE_SSL = os.environ.get('MAIL_USE_SSL', 'false').lower() == 'true'

ASSESSMENT_MODE = os.environ.get('ASSESSMENT_MODE', 'auto').lower()
MODEL_PATH = os.environ.get(
    'MODEL_PATH',
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'autism_eye_model.h5'),
)
