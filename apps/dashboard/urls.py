from django.urls import path

from .views import api, cameras, live, model, pages, panels, tags

app_name = "dashboard"

urlpatterns = [
    path("", pages.index, name="index"),
    path("stream/", pages.stream_page, name="stream"),
    path("analisis/", pages.analysis_page, name="analysis"),
    path("pengaturan/", pages.settings_page, name="settings"),
    # Endpoint JSON. Saat backend nyata siap, cukup ganti sumber data di views/api.py.
    path("panels/<slug:name>/", panels.panel, name="panel"),
    path("api/summary/", api.api_summary, name="api_summary"),
    path("api/traffic/", api.api_traffic, name="api_traffic"),
    path("api/demographics/", api.api_demographics, name="api_demographics"),
    path("api/queue/", api.api_queue, name="api_queue"),
    path("api/dwell/", api.api_dwell, name="api_dwell"),
    path("api/heatmap/", api.api_heatmap, name="api_heatmap"),
    # Video langsung + hasil deteksi
    path("api/live/config/", live.live_config, name="api_live_config"),
    path("api/live/", live.live_frame, name="api_live"),
    path("cameras/<slug:code>/stream.mjpg", live.camera_stream, name="camera_stream"),
    path("cameras/<slug:code>/snapshot.jpg", live.camera_snapshot, name="camera_snapshot"),
    path("api/calibration/<slug:code>/", live.api_calibration, name="api_calibration"),
    path("api/tags/<slug:code>/", tags.api_tag, name="api_tag"),
    path("api/model/", model.api_model, name="api_model"),
    path("api/cameras/", cameras.api_cameras, name="api_cameras"),
    path("api/cameras/test/", cameras.api_camera_test, name="api_camera_test"),
    path("api/cameras/<slug:code>/reconnect/", cameras.api_camera_reconnect, name="api_camera_reconnect"),
    path("api/cameras/<slug:code>/", cameras.api_camera_detail, name="api_camera_detail"),
    path("hls/<path:path>", live.hls_file, name="hls_file"),
]
