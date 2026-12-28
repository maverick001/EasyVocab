"""
Configuration file for BKDict Flask Application
Contains database connection settings and app configurations
"""

import base64
import os
import tempfile
from dotenv import load_dotenv

# Load environment variables from .env file if it exists
load_dotenv()


# Session cookies are signed with SECRET_KEY. These values are public (this
# repo and .env.example), so anyone could forge a logged-in cookie with them.
DEV_SECRET_KEY = 'dev-secret-key-change-in-production'
PUBLIC_SECRET_KEYS = frozenset({DEV_SECRET_KEY, 'your-secret-key-here'})


def resolve_secret_key(environ):
    """
    Pick the session signing key.

    On Vercel a real SECRET_KEY is required: the app refuses to start rather
    than sign sessions with a publicly known value. Everywhere else (local
    runs, Docker, tests) a missing key falls back to the dev value.

    Args:
        environ: mapping of environment variables (os.environ)

    Returns:
        The key to sign sessions with

    Raises:
        RuntimeError: on Vercel when SECRET_KEY is missing or a public value
    """
    # The key is returned exactly as set: trimming it would change the signing
    # key and log out existing sessions. Whitespace is ignored only for the check.
    key = environ.get('SECRET_KEY') or ''
    if environ.get('VERCEL') and (not key.strip() or key.strip() in PUBLIC_SECRET_KEYS):
        raise RuntimeError(
            'SECRET_KEY is missing or set to a publicly known placeholder. '
            'Set a long random SECRET_KEY in the Vercel project environment '
            'variables, then redeploy.'
        )
    return key or DEV_SECRET_KEY


def resolve_site_password(environ):
    """
    Read the login password.

    An empty password switches the login off. That is allowed on your own
    computer, but not on Vercel, where the address is public: the app refuses
    to start rather than show every word to anyone.

    Args:
        environ: mapping of environment variables (os.environ)

    Returns:
        SITE_PASSWORD as set, or None

    Raises:
        RuntimeError: on Vercel when SITE_PASSWORD is missing or empty
    """
    password = environ.get('SITE_PASSWORD')
    if environ.get('VERCEL') and not password:
        raise RuntimeError(
            'SITE_PASSWORD is missing or empty. Set it in the Vercel project '
            'environment variables, then redeploy.'
        )
    return password


def db_ssl_args(ca):
    """
    Connection arguments that make MySQL prove it is the real server.

    Args:
        ca: the server's CA certificate as a file path, or the file
            base64-encoded (for Vercel). Empty leaves the check off.

    Returns:
        Keyword arguments for mysql.connector

    Raises:
        ValueError: when ca is neither a certificate file nor an encoded one.
            The app must not silently connect without the check it was given.
    """
    if not ca:
        return {}
    if not os.path.isfile(ca):
        pem = base64.b64decode(''.join(ca.split()), validate=True)
        if b'BEGIN CERTIFICATE' not in pem:
            raise ValueError('DB_SSL_CA is not a certificate file or an encoded certificate')
        with tempfile.NamedTemporaryFile(suffix='.pem', delete=False) as f:
            f.write(pem)
        ca = f.name
    return {'ssl_ca': ca, 'ssl_verify_cert': True, 'ssl_verify_identity': True}


class Config:
    """
    Main configuration class for Flask application
    Uses environment variables for sensitive data (passwords, etc.)
    """

    # Flask Configuration
    SECRET_KEY = resolve_secret_key(os.environ)
    DEBUG = os.environ.get('DEBUG', 'True').lower() == 'true'
    
    # Site Password Protection (set in environment to enable; required on Vercel)
    SITE_PASSWORD = resolve_site_password(os.environ)

    # The browser leaves the login cookie off requests that other sites start
    # (Lax), and on Vercel sends it over https only. Local runs use http, where
    # a Secure cookie would be dropped and login would not work.
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = bool(os.environ.get('VERCEL'))

    # MySQL Database Configuration
    # Default to None to ensure we fail visible if .env is not loaded
    DB_HOST = os.environ.get('DB_HOST')
    DB_PORT = int(os.environ.get('DB_PORT', 3306))
    DB_USER = os.environ.get('DB_USER')
    DB_PASSWORD = os.environ.get('DB_PASSWORD')
    DB_NAME = os.environ.get('DB_NAME')
    # The database server's CA certificate; see db_ssl_args. Not a secret.
    DB_SSL_CA = os.environ.get('DB_SSL_CA', '')

    # Gemini API Configuration (OpenAI-compatible)
    GEMINI_API_KEY = os.environ.get('GOOGLE_API_KEY')
    # Default model for Generate (sample sentence, translation, auto-fill). A
    # benchmark on 25 saved words: translations ~0.8s here against ~2.4s for
    # gemini-4-hydrogen, sample sentences ~1.8s against ~2.3s.
    GEMINI_MODEL = os.environ.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
    # Model that writes the wrong options in multiple-choice quiz mode. A short
    # answer needs no big model: this one takes ~1s where gemini-4-hydrogen
    # takes ~3.4s.
    GEMINI_QUIZ_MODEL = os.environ.get('GEMINI_QUIZ_MODEL', 'gemini-3.5-flash-lite')
    GEMINI_TEMPERATURE = float(os.environ.get('GEMINI_TEMPERATURE', 0.9))
    # How much the model "thinks" before answering. 'low' cuts translation from
    # ~10-50s to ~2s with the same answers. Set empty to use each model's default.
    GEMINI_REASONING_EFFORT = os.environ.get('GEMINI_REASONING_EFFORT', 'low').strip()

    # Monitoring (Sentry errors/performance, Langfuse LLM traces).
    # Opt-in: each tool stays off until its keys are set. Everything is forced
    # off when SKIP_DB=true (the test suite), even if .env holds real keys.
    MONITORING_ENABLED = os.environ.get('SKIP_DB', '').lower() != 'true'
    MONITORING_ENVIRONMENT = (
        os.environ.get('SENTRY_ENVIRONMENT') or os.environ.get('VERCEL_ENV') or 'local'
    )
    SENTRY_DSN = os.environ.get('SENTRY_DSN')
    # Share of requests timed by Sentry. On Vercel each traced request is uploaded
    # after its reply, so a higher share keeps the function awake longer and
    # uses more of the Sentry quota.
    SENTRY_TRACES_SAMPLE_RATE = os.environ.get('SENTRY_TRACES_SAMPLE_RATE', '0.5')
    LANGFUSE_PUBLIC_KEY = os.environ.get('LANGFUSE_PUBLIC_KEY')
    LANGFUSE_SECRET_KEY = os.environ.get('LANGFUSE_SECRET_KEY')

    # Database connection pool settings (for performance with large dataset)
    DB_POOL_SIZE = int(os.environ.get('DB_POOL_SIZE', 5))
    DB_POOL_RECYCLE = int(os.environ.get('DB_POOL_RECYCLE', 3600))

    # File Upload Configuration
    # Use /tmp on Vercel because the root is read-only
    if os.environ.get('VERCEL'):
        UPLOAD_FOLDER = '/tmp'
    else:
        UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
    ALLOWED_EXTENSIONS = {'xml'}

    # XML Import Configuration
    XML_BATCH_SIZE = 1000  # Insert records in batches of 1000 for performance

    @staticmethod
    def init_app(app):
        """
        Initialize application with additional configuration if needed
        """
        # Create upload folder if it doesn't exist
        try:
            os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
        except Exception:
            # On Vercel this might fail if not in /tmp, but we handle it elsewhere
            pass


class DevelopmentConfig(Config):
    """Development environment specific configuration"""
    DEBUG = True


class ProductionConfig(Config):
    """Production environment specific configuration"""
    DEBUG = False


# Configuration dictionary for easy selection
config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
