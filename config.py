import os
import ssl
from secrets import token_hex


ON_VERCEL = os.environ.get('VERCEL') == '1'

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

SECRET_KEY = os.environ.get('SECRET_KEY') or (None if ON_VERCEL else token_hex(32))

MAIL_SERVER = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
MAIL_PORT = int(os.environ.get('MAIL_PORT') or '587')
MAIL_USERNAME = os.environ.get('MAIL_USERNAME', '')
MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD', '')
MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'true').lower() == 'true'
MAIL_USE_SSL = os.environ.get('MAIL_USE_SSL', 'false').lower() == 'true'

MODEL_PATH = os.environ.get(
    'MODEL_PATH',
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'autism_eye_model.h5'),
)
