"""Playlist groups stored in MP3 tags, including files skipped by the archive."""

import os
from glob import escape
from pathlib import Path

from mutagen.id3 import ID3, TPE1, TXXX, ID3NoHeaderError

DOWNLOAD_DATE_TAG = "TXXX:YTDownloadedAt"


def assign_playlist_group(folder: Path, video_id: str, group: str) -> int:
    """Match the stable video ID, never the mutable title. Preserve the original date."""
    if not group:
        return 0
    updated = 0
    for path in folder.rglob("*" + escape(f"[{video_id}]") + ".mp3"):
        before = path.stat()
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        if str(tags.get("TPE1", "")) == group and DOWNLOAD_DATE_TAG in tags:
            continue
        tags.add(TPE1(encoding=3, text=[group]))
        if DOWNLOAD_DATE_TAG not in tags:
            tags.add(TXXX(encoding=3, desc="YTDownloadedAt", text=[str(before.st_mtime)]))
        try:
            tags.save(path)
        finally:
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        updated += 1
    return updated
