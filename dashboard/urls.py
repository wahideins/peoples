from django.urls import path

from . import camera_views, live_views, views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("stream/", views.stream_page, name="stream"),
    path("analisis/", views.analysis_page, name="analysis"),
    path("pengaturan/", views.settings_page, name="settings"),
    # Endpoint JSON. Saat backend nyata siap, cukup ganti sumber data di views.py.
    path("api/summary/", views.api_summary, name="api_summary"),
    path("api/traffic/", views.api_traffic, name="api_traffic"),
    path("api/demographics/", views.api_demographics, name="api_demographics"),
    path("api/queue/", views.api_queue, name="api_queue"),
    path("api/dwell/", views.api_dwell, name="api_dwell"),
    path("api/heatmap/", views.api_heatmap, name="api_heatmap"),
    # Video langsung + hasil deteksi
    path("api/live/config/", live_views.live_config, name="api_live_config"),
    path("api/live/", live_views.live_frame, name="api_live"),
    path("cameras/<slug:code>/stream.mjpg", live_views.camera_stream, name="camera_stream"),
    path("cameras/<slug:code>/snapshot.jpg", live_views.camera_snapshot, name="camera_snapshot"),
    path("api/calibration/<slug:code>/", live_views.api_calibration, name="api_calibration"),
    path("api/cameras/", camera_views.api_cameras, name="api_cameras"),
    path("api/cameras/test/", camera_views.api_camera_test, name="api_camera_test"),
    path("api/cameras/<slug:code>/reconnect/", camera_views.api_camera_reconnect, name="api_camera_reconnect"),
    path("api/cameras/<slug:code>/", camera_views.api_camera_detail, name="api_camera_detail"),
    path("hls/<path:path>", live_views.hls_file, name="hls_file"),
]
