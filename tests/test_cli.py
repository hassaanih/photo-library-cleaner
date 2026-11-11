import shutil
from pathlib import Path

from app.analyzer import Settings, analyze
from app.cli import Reviewer, main, parse_group_answer, parse_single_answer
from app.pipeline.photo import analyze_photo
from app.store import Store
from tests.conftest import blurred, scene


def test_parse_group_answer():
    assert parse_group_answer("d", 3) == ("delete", set())
    assert parse_group_answer(" K ", 3) == ("keep_all", set())
    assert parse_group_answer("1 3", 3) == ("delete", {0, 2})
    assert parse_group_answer("1,2,3", 3) == ("keep_all", {0, 1, 2})
    assert parse_group_answer("4", 3)[0] == "invalid"
    assert parse_group_answer("", 3)[0] == "invalid"
    assert parse_single_answer("q") == "quit"


def _setup(make_photo, tmp_path):
    a = make_photo("IMG_1.jpg", scene(1))
    b = str(tmp_path / "IMG_1 copy.jpg")
    shutil.copy(a, b)
    c = make_photo("IMG_1_small.jpg", scene(1).resize((400, 300)))
    blurry = make_photo("blur.jpg", blurred(scene(2), 12))
    findings = analyze([analyze_photo(p) for p in (a, b, c, blurry)], Settings(check_documents=False))
    return a, b, c, blurry, findings


def _reviewer(tmp_path, answers, store=None):
    trashed = []
    r = Reviewer(
        tmp_path, store, tmp_path / "log.tsv",
        ask=lambda _: answers.pop(0),
        trash=lambda p: (trashed.append(p), Path(p).unlink()),
        viewer=lambda p: None,
    )
    return r, trashed


def test_review_deletes_suggestions_after_asking(make_photo, tmp_path):
    a, b, c, blurry, findings = _setup(make_photo, tmp_path)
    r, trashed = _reviewer(tmp_path, ["huh?", "d", "k"])
    assert r.review(findings)
    assert set(trashed) == {b, c}
    assert Path(a).exists() and Path(blurry).exists()
    assert "exact copy" in (tmp_path / "log.tsv").read_text()


def test_review_custom_keep_and_quit(make_photo, tmp_path):
    a, b, c, blurry, findings = _setup(make_photo, tmp_path)
    r, trashed = _reviewer(tmp_path, ["2", "q"])
    assert not r.review(findings)
    assert set(trashed) == {a, c}
    assert Path(blurry).exists()


def test_keep_decision_remembered(make_photo, tmp_path):
    *_, findings = _setup(make_photo, tmp_path)
    store = Store(tmp_path / "state")
    r, _ = _reviewer(tmp_path, ["k", "k"], store)
    r.review(findings)
    assert all(store.is_kept(f.key) for f in findings)
    store.close()


def test_main_dry_run_deletes_nothing(make_photo, tmp_path, capsys):
    a, b, c, blurry, _ = _setup(make_photo, tmp_path)
    assert main([str(tmp_path), "--dry-run", "--no-documents", "--workers", "1", "--state-dir", str(tmp_path / "state")]) == 0
    out = capsys.readouterr().out
    assert "1 duplicate/similar groups and 1 unwanted photos" in out
    assert all(Path(p).exists() for p in (a, b, c, blurry))
