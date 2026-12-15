"""Bounded parallel track downloads with independent yt-dlp instances."""

import queue
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from yt.application.cancellation import check_cancel
from yt.domain.downloads import DownloadRequest
from yt.domain.errors import OperationCancelled
from yt.domain.events import AppEvent, EventKind
from yt.infrastructure.runtime import ffmpeg_path, resource_root
from yt.infrastructure.youtube.archive import DownloadArchive
from yt.infrastructure.youtube.metadata import fetch_playlist
from yt.infrastructure.youtube.tags import assign_playlist_group

AUTH_HELP = (
    "YouTube требует подтверждение входа. Откройте видео в браузере и пройдите проверку. "
    "Затем выберите «Cookies…» в приложении и укажите экспорт cookies YouTube "
    "в формате Netscape (.txt). Если cookies уже выбраны, экспортируйте их заново."
)


def download_parallel(
    url, folder, quality, events, cancel, playlist_items, playlist, concurrency, cookies_file=None
):
    import yt_dlp

    counts = {"completed": 0, "skipped": 0, "failed": 0, "finished": 0}
    counts_lock = threading.Lock()
    auth_required = threading.Event()

    class Logger:
        def debug(self, message):
            if not message.startswith("[debug]"):
                events.put(AppEvent(EventKind.LOG, message))

        def warning(self, message):
            events.put(AppEvent(EventKind.LOG, "Предупреждение: " + message))

        def error(self, message):
            events.put(AppEvent(EventKind.LOG, "Ошибка: " + message))

    try:
        check_cancel(cancel)
        concurrency = int(concurrency)
        if not 1 <= concurrency <= 6:
            raise ValueError("Выберите от 1 до 6 одновременных загрузок.")
        playlist = playlist or fetch_playlist(url, cancel, playlist_items)
        check_cancel(cancel)
        entries = playlist["entries"]
        events.put(AppEvent(EventKind.PLAYLIST, playlist))
        pending = queue.Queue()
        video_locks = {entry["id"]: threading.Lock() for entry in entries}
        for entry in entries:
            pending.put(entry)
        ffmpeg = ffmpeg_path()
        archive = DownloadArchive(Path(folder) / ".yt-archive.txt")

        def process(entry):
            last_update = 0

            def track(state, **extra):
                events.put(
                    AppEvent(EventKind.TRACK, {"key": entry["key"], "state": state, **extra})
                )

            def progress(data):
                nonlocal last_update
                check_cancel(cancel)
                if data["status"] == "downloading":
                    now = time.monotonic()
                    if now - last_update < 0.12:
                        return
                    last_update = now
                    total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                    percent = (
                        min(100, data.get("downloaded_bytes", 0) / total * 100) if total else 0
                    )
                    track(
                        "downloading", percent=percent, speed=data.get("speed"), eta=data.get("eta")
                    )
                elif data["status"] == "finished":
                    track("converting", percent=100, speed=0)

            def postprocess(data):
                check_cancel(cancel)
                if data["status"] == "started":
                    track("converting", percent=100, speed=0)

            try:
                check_cancel(cancel)
                if not entry["available"]:
                    track("unavailable")
                    return "failed"
                # A duplicate video must wait until the first copy has written its archive entry.
                # Other IDs run independently; archive reads/writes are synchronized below.
                lock = video_locks[entry["id"]]
                while not lock.acquire(timeout=0.1):
                    check_cancel(cancel)
                try:
                    check_cancel(cancel)
                    options = {
                        "format": "bestaudio/best",
                        "paths": {"home": folder},
                        "outtmpl": {"default": "%(title).160B [%(id)s].%(ext)s"},
                        "windowsfilenames": True,
                        "noplaylist": True,
                        "ignoreerrors": False,
                        "download_archive": archive.snapshot(),
                        "ffmpeg_location": ffmpeg,
                        "postprocessors": [
                            {
                                "key": "FFmpegExtractAudio",
                                "preferredcodec": "mp3",
                                "preferredquality": quality,
                            }
                        ],
                        "progress_hooks": [progress],
                        "postprocessor_hooks": [postprocess],
                        "logger": Logger(),
                        "quiet": True,
                        "noprogress": True,
                        "socket_timeout": 20,
                        "retries": 3,
                        "continuedl": True,
                    }
                    deno, node = (
                        resource_root() / "bin" / "deno.exe",
                        resource_root() / "bin" / "node.exe",
                    )
                    options["js_runtimes"] = (
                        {"deno": {"path": str(deno)}}
                        if deno.exists()
                        else {
                            "node": {"path": str(node)} if node.exists() else {},
                        }
                    )
                    # Each SDK instance gets a snapshot. Persist only completed MP3s through our adapter.
                    with ExitStack() as stack:
                        if cookies_file is not None:
                            # yt-dlp writes its jar on close. Isolate workers and preserve the export.
                            temporary = stack.enter_context(
                                TemporaryDirectory(prefix="yt-cookies-")
                            )
                            cookie_copy = Path(temporary) / "cookies.txt"
                            shutil.copyfile(cookies_file, cookie_copy)
                            options["cookiefile"] = str(cookie_copy)
                        downloader = stack.enter_context(yt_dlp.YoutubeDL(options))
                        if downloader.in_download_archive(
                            {"id": entry["id"], "extractor_key": "Youtube"}
                        ):
                            assign_playlist_group(
                                Path(folder), entry["id"], playlist.get("title", "")
                            )
                            track("skipped", percent=100)
                            return "skipped"
                        track("downloading", percent=0, speed=0)
                        info = downloader.extract_info(
                            "https://www.youtube.com/watch?v=" + entry["id"], download=True
                        )
                        if not info:
                            raise ValueError("Видео недоступно")
                        assign_playlist_group(Path(folder), entry["id"], playlist.get("title", ""))
                        archive.record(entry["id"])
                        check_cancel(cancel)
                        track("done", percent=100, duration=info.get("duration"))
                        events.put(AppEvent(EventKind.LOG, "Готово: " + entry["title"]))
                        return "completed"
                finally:
                    lock.release()
            except Exception as error:
                if cancel.is_set() or isinstance(error, OperationCancelled):
                    track("stopped")
                    return None
                track("error")
                events.put(
                    AppEvent(EventKind.LOG, f"Не удалось скачать «{entry['title']}»: {error}")
                )
                if "sign in to confirm" in str(error).lower():
                    auth_required.set()
                    events.put(AppEvent(EventKind.LOG, AUTH_HELP))
                return "failed"

        def worker():
            while not cancel.is_set() and not auth_required.is_set():
                try:
                    entry = pending.get_nowait()
                except queue.Empty:
                    return
                result = process(entry)
                if result is not None:
                    with counts_lock:
                        counts[result] += 1
                        counts["finished"] += 1
                        events.put(
                            AppEvent(
                                EventKind.OVERALL,
                                {
                                    "finished": counts["finished"],
                                    "total": len(entries),
                                    "failed": counts["failed"],
                                },
                            )
                        )

        # Submit only the bounded workers, so cancellation leaves the rest of the queue untouched.
        with ThreadPoolExecutor(
            max_workers=concurrency, thread_name_prefix="YT-download"
        ) as executor:
            futures = [executor.submit(worker) for _ in range(min(concurrency, len(entries)))]
            for future in futures:
                future.result()
        if cancel.is_set():
            result = "Остановлено. Можно продолжить повторным запуском."
        elif counts["failed"]:
            result = f"Завершено с ошибками. Новых MP3: {counts['completed']}, пропущено: {counts['skipped']}, ошибок: {counts['failed']}."
            if auth_required.is_set():
                result += " " + AUTH_HELP
        else:
            result = (
                f"Готово! Новых MP3: {counts['completed']}. Ранее скачанных: {counts['skipped']}."
            )
        events.put(AppEvent(EventKind.DONE, result))
    except Exception as error:
        events.put(
            AppEvent(
                EventKind.DONE,
                "Остановлено. Можно продолжить повторным запуском."
                if cancel.is_set()
                else f"Ошибка: {error}",
            )
        )


class YoutubeDownloadService:
    def download(self, request: DownloadRequest, events, cancel):
        download_parallel(
            request.url,
            str(request.folder),
            request.quality,
            events,
            cancel,
            request.playlist_items,
            request.playlist,
            request.concurrency,
            request.cookies_file,
        )
