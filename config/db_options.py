"""Database SSL/TLS options helper for MySQL connections."""
import os


def get_mysql_options(env=None) -> dict:
    """Return MySQL OPTIONS dict from DB_SSL_CA or DB_SSL_REQUIRED."""
    source = env if env is not None else os.environ
    ca_path = (source.get('DB_SSL_CA') or '').strip()
    if ca_path:
        return {'ssl': {'ca': ca_path}}
    ssl_required = (source.get('DB_SSL_REQUIRED') or 'False').strip().lower() in ('1', 'true', 'yes')
    if ssl_required:
        return {'ssl_mode': 'REQUIRED'}
    return {}
