from badr_sync.models import Media
from badr_sync.survey import estimate_monthly_usd, summarize


def test_summarize_and_estimate():
    s = summarize([("a", Media("audio", "audio/mpeg", 1_000_000_000)),
                   ("a", Media("video", "video/mp4", 20_000_000_000)), ("a", None)])
    assert s["a"]["audio"] == {"count": 1, "bytes": 1_000_000_000} and s["a"]["text"]["count"] == 1
    assert round(estimate_monthly_usd(110 * 1024**3), 2) == 1.50
    assert estimate_monthly_usd(5 * 1024**3) == 0
