import os
os.environ['DEBUG']='True'
os.environ['USE_SQLITE']='True'
from config.settings import *
DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':BASE_DIR/'presentation_work'/'demo_capture.sqlite3'}}
ALLOWED_HOSTS=['127.0.0.1','localhost','testserver']
SECURE_SSL_REDIRECT=False
SESSION_COOKIE_SECURE=False
CSRF_COOKIE_SECURE=False
SESSION_ENGINE='django.contrib.sessions.backends.signed_cookies'
MEDIA_ROOT=BASE_DIR/'presentation_work'/'demo_media'
SEED_USER_PASSWORD='Demo-Local-Presentation-7285!'
CHANNEL_LAYERS={'default':{'BACKEND':'channels.layers.InMemoryChannelLayer'}}
