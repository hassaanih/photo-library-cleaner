import shutil
from pathlib import Path

from PIL import Image, ImageChops

from app.analyzer import Settings, analyze, scan
from app.pipeline.photo import analyze_photo
from app.pipeline.screenshots import is_screenshot
from app.store import Store
from tests.conftest import blurred, scene

SETTINGS = Settings(check_documents=False, workers=1)


def _analyze(paths, settings=SETTINGS):
    return analyze([analyze_photo(p) for p in paths], settings)


def test_exact_and_near_duplicates_grouped_with_best_as_keeper(make_photo, tmp_path):
    original = make_photo("a/IMG_1.jpg", scene(1), quality=95)
    copy = str(tmp_path / "b" / "IMG_1(1).jpg")
    Path(copy).parent.mkdir()
    shutil.copy(original, copy)
    small = make_photo("c/IMG_1_small.jpg", scene(1).resize((400, 300)), quality=70)
    make_photo("other.jpg", scene(2))

    findings = _analyze([original, copy, small, str(tmp_path / "other.jpg")])
    groups = [f for f in findings if f.kind != "single"]

    assert len(groups) == 1
    g = groups[0]
    assert g.kind == "duplicates"
    assert g.photos[0].path == original  # full size, and not the "(1)" copy
    assert g.delete == {copy, small}
    assert g.reasons[copy] == "exact copy"


def test_burst_shots_grouped_and_sharpest_kept(make_photo):
    # Camera moved a little between frames: too different for a duplicate, close enough for a burst.
    moved = ImageChops.offset(scene(3), 40, 20)
    sharp = make_photo("b1.jpg", scene(3), exif_time="2024:05:01 10:00:00")
    soft = make_photo("b2.jpg", blurred(moved, 2), exif_time="2024:05:01 10:00:02")
    later = make_photo("b3.jpg", ImageChops.offset(scene(3), -40, -20), exif_time="2024:05:01 11:00:00")

    groups = [f for f in _analyze([sharp, soft, later]) if f.kind != "single"]

    assert len(groups) == 1
    assert groups[0].kind == "similar"
    assert [p.path for p in groups[0].photos] == [sharp, soft]  # 1 hour later is not a burst


def test_single_flags(make_photo):
    good = make_photo("good.jpg", scene(4))
    blurry = make_photo("blurry.jpg", blurred(scene(5), 12))
    dark = make_photo("dark.jpg", Image.eval(scene(6), lambda v: v // 12))
    shot = make_photo("Screenshot_20240101.png", scene(7, size=(1080, 2400)))

    reasons = {f.photos[0].path: f.reasons[f.photos[0].path] for f in _analyze([good, blurry, dark, shot]) if f.kind == "single"}

    assert reasons == {blurry: "blurry", dark: "too dark", shot: "screenshot"}


def test_screenshot_heuristic_without_name():
    assert is_screenshot("x/IMG.png", 1170, 2532, camera=None)  # iPhone screen ratio
    assert not is_screenshot("x/IMG.png", 1170, 2532, camera="Apple iPhone 13")
    assert not is_screenshot("x/IMG.jpg", 1920, 1080, camera=None)


def test_takeout_sidecar_supplies_date(make_photo, tmp_path):
    p = make_photo("t.jpg", scene(8))
    (tmp_path / "t.jpg.supplemental-metadata.json").write_text('{"photoTakenTime": {"timestamp": "1700000000"}}')
    assert analyze_photo(p).taken_at == 1700000000.0


def test_unreadable_file_reported_not_crashing(tmp_path):
    bad = tmp_path / "broken.jpg"
    bad.write_bytes(b"not an image")
    assert analyze_photo(str(bad)).error
    assert analyze([analyze_photo(str(bad))], SETTINGS) == []


def test_scan_uses_cache(make_photo, tmp_path):
    p = make_photo("c.jpg", scene(9))
    store = Store(tmp_path / "state")
    first = scan([p], SETTINGS, store)
    calls = []
    second = scan([p], SETTINGS, store, progress=lambda d, t: calls.append(d))
    assert second[0] == first[0]
    assert calls == [1]  # served from cache, no analysis pass
    store.close()
