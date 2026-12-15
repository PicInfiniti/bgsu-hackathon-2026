from django.apps import AppConfig


class AiConfig(AppConfig):
    name = 'ai'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        from backend import aivana
        from .usage import record
        if record not in aivana._usage_listeners:
            aivana.on_usage(record)  # count every Aivana call (numbers only)
        from .status import budget_guard, hard_guard
        aivana.before_send(hard_guard)     # server limits from the environment ($0 budget); checked first
        aivana.before_send(budget_guard)  # at 100% of the coach's AI budget, nothing is sent
