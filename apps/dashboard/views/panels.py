"""Endpoint potongan HTML panel: /panels/<nama>/?camera=&range=. Diambil ulang oleh panels.js."""
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from ..services import panels as svc

# nama panel -> (template, fungsi penyedia konteks)
PANELS = {
    "camera_tabs": "dashboard/partials/camera_tabs.html",
    "range_toggle": "dashboard/partials/range_toggle.html",
    "kpi_cards": "dashboard/partials/kpi_cards.html",
    "traffic_chart": "dashboard/partials/traffic_chart.html",
    "demographics": "dashboard/partials/demographics.html",
    "queue": "dashboard/partials/queue.html",
    "dwell": "dashboard/partials/dwell.html",
    "heatmap": "dashboard/partials/heatmap.html",
}


def context_for(name, camera_id, period):
    ctx = svc.build(camera_id, period)
    if name == "kpi_cards":
        ctx["kpi"] = svc.kpi(period)
    elif name == "traffic_chart":
        ctx["traffic"] = svc.traffic(period)
    elif name == "demographics":
        ctx["demo"] = svc.demographics(period)
    elif name == "queue":
        ctx["queue"] = svc.queue()
    elif name == "dwell":
        ctx["dwell"] = svc.dwell(camera_id or None)
    elif name == "heatmap":
        ctx["heat"] = svc.heatmap(period)
    return ctx


@require_GET
def panel(request, name):
    template = PANELS.get(name)
    if template is None:
        raise Http404("Panel tidak dikenal.")
    camera_id = svc.pick_camera(request.GET.get("camera", ""))
    period = svc.clean_range(request.GET.get("range"))
    response = render(request, template, context_for(name, camera_id, period))
    response["Cache-Control"] = "no-store"
    return response
