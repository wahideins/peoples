import os
import sys

from django.apps import AppConfig


class DashboardConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.dashboard"

    def ready(self):
        # Kamera berdeteksi dihidupkan sejak server berjalan agar penghitungan tak bergantung penonton.
        # `runserver` memakai proses induk + anak (autoreload): hanya anak (RUN_MAIN) yang menyalakan.
        if len(sys.argv) > 1 and sys.argv[1] == "runserver":
            if os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv:
                from . import runtime

                runtime.start_all()
