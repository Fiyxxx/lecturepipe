import pytest

from lecturepipe.acquisition.download import AcquisitionError, download_video


class _FakeYDL:
    calls = []

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def download(self, urls):
        _FakeYDL.calls.append((self.opts, urls))


class _FailingYDL(_FakeYDL):
    def download(self, urls):
        import yt_dlp
        raise yt_dlp.utils.DownloadError("auth failed")


def test_download_video_success(tmp_path):
    _FakeYDL.calls = []
    out_path = str(tmp_path / "video.mp4")
    result = download_video("https://panopto.example.com/x", "cookies.txt", out_path, ydl_class=_FakeYDL)
    assert result == out_path
    opts, urls = _FakeYDL.calls[0]
    assert opts["outtmpl"] == out_path
    assert opts["cookiefile"] == "cookies.txt"
    assert urls == ["https://panopto.example.com/x"]


def test_download_video_failure_raises_acquisition_error(tmp_path):
    with pytest.raises(AcquisitionError):
        download_video("https://panopto.example.com/x", "cookies.txt", str(tmp_path / "v.mp4"), ydl_class=_FailingYDL)
