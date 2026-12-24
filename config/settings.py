"""Configuração do InvestPOA. Tudo o que muda por ambiente vem do .env (ver .env.example)."""
import os
import re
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
CONTATO_DESTINO = os.environ.get('INVESTPOA_CONTATO_DESTINO', '').strip() or 'contato@fundoamanha.com'  # recebe as mensagens do formulário de contato
# Cloudflare Turnstile no formulário de contato (desafio invisível contra robôs). Sem as duas chaves, o desafio fica desligado.
TURNSTILE_CHAVE_SITE = os.environ.get('INVESTPOA_TURNSTILE_CHAVE_SITE', '').strip()
TURNSTILE_CHAVE_SECRETA = os.environ.get('INVESTPOA_TURNSTILE_CHAVE_SECRETA', '').strip()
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
    'observatorio.middleware_seguranca.LimitePorIP',
    'observatorio.robos.BloqueioRobosIA',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'observatorio.medicao.Medicao',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'observatorio.middleware_seguranca.CabecalhosSeguranca',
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

# gis.W001 (GDAL < 3.9): o risco é abrir referências espaciais (SRS) maliciosas enviadas por terceiros. Aqui o
# sistema só lê a malha e os pontos das fontes públicas que nós mesmos baixamos; nenhum SRS vem de usuário.
SILENCED_SYSTEM_CHECKS = ['gis.W001']

AUTHENTICATION_BACKENDS = ['observatorio.auth.EmailOuUsuarioBackend']

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}},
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
# Estado da segurança (bloqueios, contadores, trava de login): Redis, para valer em todos os workers do gunicorn.
# No desenvolvimento sem Redis fica em memória.
_REDIS_SEG = os.environ.get('INVESTPOA_REDIS_SEGURANCA_URL') or ('redis://127.0.0.1:6379/12' if not DEBUG else os.environ.get('INVESTPOA_REDIS_URL', '').replace('/11', '/12'))
CACHES['seguranca'] = ({'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': _REDIS_SEG, 'KEY_PREFIX': 'investpoa'}
                       if _REDIS_SEG else {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'investpoa-seg'})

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

# Celery (atualização automática dos dados). Fila no Redis local; no desenvolvimento (DEBUG) as tarefas rodam na hora, sem Redis.
CELERY_BROKER_URL = os.environ.get('INVESTPOA_REDIS_URL') or 'redis://127.0.0.1:6379/11'
CELERY_IMPORTS = ('observatorio.tarefas',)
CELERY_TASK_ALWAYS_EAGER = DEBUG and not os.environ.get('INVESTPOA_REDIS_URL')
CELERY_BROKER_TRANSPORT_OPTIONS = {'visibility_timeout': 86400}  # tarefas de carga duram horas: sem reentrega
CELERY_WORKER_CONCURRENCY = 1
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TIMEZONE = TIME_ZONE
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
from celery.schedules import crontab  # noqa: E402
CELERY_BEAT_SCHEDULE = {'verificar-atualizacoes': {'task': 'observatorio.tarefas.verificar_atualizacoes', 'schedule': crontab(hour=5, minute=0)}}

# Pasta com os .js gerados pelos scripts de extração (lida por `manage.py carregar_dados`).
DADOS_GERADOS = BASE_DIR / 'extracao' / 'saida'

# Arquivos públicos baixados (CNPJ, malha, CNEFE, RAIS, CAGED). Ficam fora do Git e podem ser apagados após a carga.
FONTES_DIR = Path(os.environ.get('INVESTPOA_FONTES_DIR') or BASE_DIR / 'var' / 'fontes')

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = (os.environ.get('DJANGO_HTTPS') or '1') == '1'
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS') or 0)  # 31536000 depois de validar o HTTPS
    SECURE_CONTENT_TYPE_NOSNIFF = True

# ── Segurança ────────────────────────────────────────────────────────────────
def _lista(nome):
    return [v.strip() for v in os.environ.get(nome, '').split(',') if v.strip()]


def _num(nome, padrao):
    return int(os.environ.get(nome) or padrao)


SEGURANCA_LIMITE_ATIVO = (os.environ.get('INVESTPOA_LIMITE_ATIVO') or '1') == '1'
SEGURANCA_REQS_POR_MINUTO = _num('INVESTPOA_REQS_POR_MINUTO', 1500)       # por IP (rede compartilhada, como o telão, precisa de folga)
SEGURANCA_NEGADAS_MAX = _num('INVESTPOA_NEGADAS_MAX', 200)               # 403/404 por IP na janela abaixo
SEGURANCA_JANELA_NEGADAS = 300
SEGURANCA_BLOQUEIO_MINUTOS = _num('INVESTPOA_BLOQUEIO_MINUTOS', 5)      # dobra a cada reincidência em 24 h (teto abaixo)
SEGURANCA_BLOQUEIO_TETO = _num('INVESTPOA_BLOQUEIO_TETO', 60)
SEGURANCA_VARREDURA_MINUTOS = _num('INVESTPOA_VARREDURA_MINUTOS', 60)
SEGURANCA_LOGIN_TENTATIVAS = _num('INVESTPOA_LOGIN_TENTATIVAS', 5)
SEGURANCA_LOGIN_BLOQUEIO_MINUTOS = _num('INVESTPOA_LOGIN_BLOQUEIO_MINUTOS', 15)
SEGURANCA_IPS_LIBERADOS = _lista('INVESTPOA_IPS_LIBERADOS')             # IPs/redes (CIDR) que nunca são bloqueados
# Content-Security-Policy: começa só relatando (o navegador avisa no console o que bloquearia). INVESTPOA_CSP_BLOQUEAR=1 liga de verdade.
SEGURANCA_CSP_BLOQUEAR = os.environ.get('INVESTPOA_CSP_BLOQUEAR', '0') == '1'
SEGURANCA_CSP = os.environ.get('INVESTPOA_CSP', (
    "default-src 'self'; img-src 'self' data: blob: https:; style-src 'self' 'unsafe-inline' https:; "
    "script-src 'self' 'unsafe-inline' https:; font-src 'self' data: https:; connect-src 'self' https:; "
    "frame-src https://challenges.cloudflare.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"))

# Origens autorizadas a exibir o /telao dentro de outra página (iframe). Vazio = ninguém (padrão: bloqueio total).
# Só aceita https://host[:porta]; qualquer outro formato é descartado, para o valor nunca virar cabeçalho malformado.
TELAO_EMBUTIR_EM = [o for o in _lista('INVESTPOA_TELAO_EMBUTIR_EM') if re.fullmatch(r'https://[A-Za-z0-9.-]+(:\d{1,5})?', o)]

# Sessão e cookies: expira por inatividade, não é lida por JavaScript e não vai em requisições de outros sites.
SESSION_COOKIE_AGE = _num('INVESTPOA_SESSAO_HORAS', 8) * 3600
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = 'Lax'
PASSWORD_RESET_TIMEOUT = 3600
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
DATA_UPLOAD_MAX_MEMORY_SIZE = 30 * 1024 * 1024    # a gestão sobe .js de dados (nginx limita em 30m)
DATA_UPLOAD_MAX_NUMBER_FIELDS = 2000
FILE_UPLOAD_PERMISSIONS = 0o640

if not DEBUG:
    SESSION_COOKIE_NAME = '__Secure-sessionid' if SESSION_COOKIE_SECURE else 'sessionid'
    SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
    SECURE_HSTS_PRELOAD = False  # ligar só depois de conferir que todos os subdomínios têm HTTPS
    # O redirecionamento para HTTPS é do nginx (a checagem do deploy fala com o gunicorn por socket, em HTTP).
