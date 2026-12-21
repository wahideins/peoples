from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("camera/stream/", views.camera_stream, name="camera_stream"),
    path("api/camera-status/", views.camera_status, name="camera_status"),
    # Endpoint JSON. Saat backend nyata siap, cukup ganti sumber data di views.py.
    path("api/summary/", views.api_summary, name="api_summary"),
    path("api/traffic/", views.api_traffic, name="api_traffic"),
    path("api/demographics/", views.api_demographics, name="api_demographics"),
    path("api/queue/", views.api_queue, name="api_queue"),
    path("api/dwell/", views.api_dwell, name="api_dwell"),
    path("api/heatmap/", views.api_heatmap, name="api_heatmap"),
]
