from django.apps import AppConfig


class AiConfig(AppConfig):
    name = 'ai'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        from backend import aivana
        from .usage import record
        if record not in aivana._usage_listeners:
            aivana.on_usage(record)  # count every Aivana call (numbers only)
