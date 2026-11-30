"""Compact diagnostics text for OpenCV preview. These are not visitor-count KPIs."""
def diagnostics_lines(stats, elapsed_ms=None):
    lines = [
        f"Detections tracked now: {stats.get('active_tracks', 0)}",
        f"New IDs this frame: {stats.get('new_ids_this_frame', 0)}",
        f"IDs generated (session, diagnostic): {stats.get('ids_generated_session', 0)}",
        f"Missing since previous frame: {stats.get('tracks_missing_since_previous_frame', 0)}",
    ]
    if elapsed_ms is not None:
        lines.append(f"Tracker update: {elapsed_ms:.1f} ms")
    return lines
