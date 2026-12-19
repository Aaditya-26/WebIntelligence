import logging
import logging.handlers

from django.conf import settings
from django.test.runner import DiscoverRunner


class PlatformTestRunner(DiscoverRunner):
    """Test runner that suppresses file logging to logs/platform.log and enables demo fixtures."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        settings.ALLOW_DEMO_MODE = True
        settings.CRAWL_SYNC = True
        root_logger = logging.getLogger()
        for handler in list(root_logger.handlers):
            if isinstance(handler, (logging.FileHandler, logging.handlers.RotatingFileHandler)):
                root_logger.removeHandler(handler)
                root_logger.addHandler(logging.NullHandler())
