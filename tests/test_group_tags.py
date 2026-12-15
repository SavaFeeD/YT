"""Group updates preserve unrelated tags, timestamps, and stable video identity."""

import os

from mutagen.id3 import ID3, TIT2, TPE1

from yt.infrastructure.youtube.tags import assign_playlist_group


def test_group_updates_existing_mp3_and_preserves_original_date(tmp_path):
    path = tmp_path / "Old title [abcdefghijk].mp3"
    tags = ID3()
    tags.add(TIT2(encoding=3, text=["Original title"]))
    tags.add(TPE1(encoding=3, text=["Original artist"]))
    tags.save(path)
    os.utime(path, (1700000000, 1700000000))
    before = path.stat().st_mtime_ns
    assert assign_playlist_group(tmp_path, "abcdefghijk", "Плейлист А") == 1
    saved = ID3(path)
    assert str(saved["TPE1"]) == "Плейлист А"
    assert str(saved["TIT2"]) == "Original title"
    assert float(str(saved["TXXX:YTDownloadedAt"])) == 1700000000
    assert path.stat().st_mtime_ns == before
    assert assign_playlist_group(tmp_path, "abcdefghijk", "Плейлист Б") == 1
    saved = ID3(path)
    assert str(saved["TPE1"]) == "Плейлист Б"
    assert float(str(saved["TXXX:YTDownloadedAt"])) == 1700000000
    assert assign_playlist_group(tmp_path, "abcdefghijk", "Плейлист Б") == 0


def test_only_matching_video_id_is_updated_including_subfolders(tmp_path):
    subfolder = tmp_path / "nested"
    subfolder.mkdir()
    target = subfolder / "Title [abcdefghijk].mp3"
    unrelated = tmp_path / "Title [differentid].mp3"
    for path in (target, unrelated):
        ID3().save(path)
    assert assign_playlist_group(tmp_path, "abcdefghijk", "Group") == 1
    assert str(ID3(target)["TPE1"]) == "Group"
    assert "TPE1" not in ID3(unrelated)
