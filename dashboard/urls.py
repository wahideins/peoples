from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    # Endpoint JSON. Saat backend nyata siap, cukup ganti sumber data di views.py.
    path("api/summary/", views.api_summary, name="api_summary"),
    path("api/traffic/", views.api_traffic, name="api_traffic"),
    path("api/demographics/", views.api_demographics, name="api_demographics"),
    path("api/queue/", views.api_queue, name="api_queue"),
    path("api/dwell/", views.api_dwell, name="api_dwell"),
    path("api/heatmap/", views.api_heatmap, name="api_heatmap"),
]
