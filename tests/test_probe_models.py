from PIL import Image

from duka.probe_models import LIMIT, SAMPLE_LIST, attempt, clip, make_image


def test_clip_truncates_long_output_and_keeps_short_output():
    assert clip({"a": 1}) == '{"a": 1}'
    assert len(clip("x" * 5000)) <= LIMIT + 5


def test_attempt_reports_errors_instead_of_raising(capsys):
    def boom():
        raise RuntimeError("model not loaded")

    attempt("broken call", boom)
    attempt("working call", lambda: {"text": "ok"})
    output = capsys.readouterr().out
    assert "ERROR RuntimeError: model not loaded" in output
    assert '"text": "ok"' in output


def test_make_image_writes_a_readable_png(tmp_path):
    path = make_image(tmp_path / "nested" / "list.png")
    with Image.open(path) as image:
        assert image.size == (900, 260)
    assert len(SAMPLE_LIST) == 3
