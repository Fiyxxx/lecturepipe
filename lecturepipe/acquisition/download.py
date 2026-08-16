import yt_dlp


class AcquisitionError(Exception):
    pass


def download_video(url: str, cookies_path: str, out_path: str, ydl_class=None) -> str:
    ydl_class = ydl_class or yt_dlp.YoutubeDL
    opts = {"outtmpl": out_path, "cookiefile": cookies_path, "quiet": True}
    try:
        with ydl_class(opts) as ydl:
            ydl.download([url])
    except yt_dlp.utils.DownloadError as e:
        raise AcquisitionError(
            f"download failed (likely expired cookies): {e}. "
            "Run `lecturepipe auth refresh` and try again."
        ) from e
    return out_path
