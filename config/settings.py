"""Configuração do Invest POA. Tudo o que muda por ambiente vem do .env (ver .env.example)."""
import os
from pathlib import Path

import dj_database_url
from django.core.management.utils import get_random_secret_key
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

DEBUG = os.environ.get('DJANGO_DEBUG', '0') == '1'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or (get_random_secret_key() if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError('Defina DJANGO_SECRET_KEY no .env (ou DJANGO_DEBUG=1 para desenvolvimento).')
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()]

# Área de gestão própria (sem Django admin), em prefixo configurável. O site público não tem login, exceto a área do assistente Rê (/entrar), que abre as camadas 2 e 3.
# Endereço público do site, usado no QR code do telão (vazio: usa o endereço da requisição).
URL_PUBLICA = os.environ.get('INVESTPOA_URL_PUBLICA', '').strip()
CONTATO_PRIVACIDADE = os.environ.get('INVESTPOA_CONTATO_PRIVACIDADE', '').strip()  # e-mail do encarregado/canal de privacidade
GESTAO_URL = os.environ.get('INVESTPOA_GESTAO_URL', 'gestao/').strip('/') + '/'
LOGIN_URL = '/' + GESTAO_URL + 'entrar'
LOGIN_REDIRECT_URL = '/' + GESTAO_URL
LOGOUT_REDIRECT_URL = LOGIN_URL

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.gis',
    'observatorio',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'observatorio.robos.BloqueioRobosIA',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'

TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [BASE_DIR / 'templates'],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
        'observatorio.contexto.edicoes',
        'observatorio.contexto.assistente',
        'observatorio.contexto.marca',
    ]},
}]

# PostgreSQL com PostGIS (DATABASE_URL=postgres://usuario:senha@127.0.0.1:5432/investpoa_db). A extensão `postgis`
# precisa existir no banco. A geocodificação e o bairro de cada empresa dependem dela.
DATABASES = {'default': dj_database_url.config(conn_max_age=60)}
if not DATABASES['default']:
    raise RuntimeError('Defina DATABASE_URL no .env (PostgreSQL com PostGIS).')
DATABASES['default']['ENGINE'] = 'django.contrib.gis.db.backends.postgis'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTHENTICATION_BACKENDS = ['observatorio.auth.EmailOuUsuarioBackend']

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'pt-br'
TIME_ZONE = 'America/Sao_Paulo'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage' if not DEBUG
                    else 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

# As respostas agregadas só mudam a cada carga; ficam em memória e a carga as invalida.
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'investpoa'}}

# E-mail: SMTP (Brevo ou outro) lido do .env; sem senha em desenvolvimento, nada sai (o link aparece no console).
# Com BREVO_API_KEY o envio usa a API da Brevo (ver observatorio/envio.py).
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND') or 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.environ.get('EMAIL_HOST') or 'smtp-relay.brevo.com'
EMAIL_PORT = int(os.environ.get('EMAIL_PORT') or 587)
EMAIL_USE_TLS = (os.environ.get('EMAIL_USE_TLS') or 'True').lower() == 'true'
EMAIL_USE_SSL = (os.environ.get('EMAIL_USE_SSL') or 'False').lower() == 'true'
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', '')
SERVER_EMAIL = os.environ.get('SERVER_EMAIL', DEFAULT_FROM_EMAIL)

# Pasta com os .js gerados pelos scripts de extração (lida por `manage.py carregar_dados`).
DADOS_GERADOS = BASE_DIR / 'extracao' / 'saida'

# Arquivos públicos baixados (CNPJ, malha, CNEFE, RAIS, CAGED). Ficam fora do Git e podem ser apagados após a carga.
FONTES_DIR = Path(os.environ.get('INVESTPOA_FONTES_DIR') or BASE_DIR / 'var' / 'fontes')

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = (os.environ.get('DJANGO_HTTPS') or '1') == '1'
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS') or 0)  # 31536000 depois de validar o HTTPS
    SECURE_CONTENT_TYPE_NOSNIFF = True
