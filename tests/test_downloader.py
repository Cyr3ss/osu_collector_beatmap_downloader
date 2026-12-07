import hashlib
import io
import os
import tempfile
import unittest
import zipfile
from unittest.mock import MagicMock, patch

from downloader import collector_api, config, mirrors, osu_client, osu_db


class TestOsuDb(unittest.TestCase):
    def test_uleb128_roundtrip(self):
        for val in (0, 1, 127, 128, 300, 16384, 1_000_000):
            buf = io.BytesIO()
            osu_db.write_uleb128(buf, val)
            buf.seek(0)
            self.assertEqual(osu_db.read_uleb128(buf), val)

    def test_osu_string_roundtrip_unicode(self):
        for text in ("", "My Collection", "Коллекция ★ 2026 日本語"):
            buf = io.BytesIO()
            osu_db.write_osu_string(buf, text)
            buf.seek(0)
            self.assertEqual(osu_db.read_osu_string(buf), text)

    def test_read_osu_string_invalid_marker(self):
        buf = io.BytesIO(b"\x05abc")
        with self.assertRaises(ValueError):
            osu_db.read_osu_string(buf)

    def test_update_collection_db_create_merge_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "collection.db")
            h1 = "a" * 32
            h2 = "b" * 32
            h3 = "c" * 32

            added = osu_db.update_collection_db(db_path, "Jump Practice", [h1, h1, h2])
            self.assertEqual(added, 2)
            self.assertTrue(os.path.exists(db_path))
            self.assertFalse(os.path.exists(db_path + ".tmp"))

            version, colls = osu_db.read_collection_db(db_path)
            self.assertEqual(version, osu_db.DEFAULT_DB_VERSION)
            self.assertEqual(colls, {"Jump Practice": [h1, h2]})

            # Add new map + duplicate map + second collection
            added2 = osu_db.update_collection_db(db_path, "Jump Practice", [h2, h3])
            self.assertEqual(added2, 1)
            self.assertTrue(os.path.exists(db_path + ".bak"))

            added3 = osu_db.update_collection_db(db_path, "Stream Maps", [h3])
            self.assertEqual(added3, 1)

            version2, colls2 = osu_db.read_collection_db(db_path)
            self.assertEqual(version2, osu_db.DEFAULT_DB_VERSION)
            self.assertEqual(
                colls2,
                {
                    "Jump Practice": [h1, h2, h3],
                    "Stream Maps": [h3],
                },
            )

    def test_osz_and_folder_md5_difficulty_filtering(self):
        with tempfile.TemporaryDirectory() as tmp:
            osz_path = os.path.join(tmp, "12345.osz")
            folder_path = os.path.join(tmp, "12345 Artist - Title")
            os.makedirs(folder_path)

            diff_easy = b"easy diff content"
            diff_hard = b"hard diff content"
            diff_extra = b"extra diff content"
            md5_easy = hashlib.md5(diff_easy).hexdigest()
            md5_extra = hashlib.md5(diff_extra).hexdigest()

            with zipfile.ZipFile(osz_path, "w") as z:
                z.writestr("Easy.osu", diff_easy)
                z.writestr("Hard.osu", diff_hard)
                z.writestr("Extra.osu", diff_extra)
                z.writestr("audio.mp3", b"audio")

            for name, data in (
                ("Easy.osu", diff_easy),
                ("Hard.osu", diff_hard),
                ("Extra.osu", diff_extra),
            ):
                with open(os.path.join(folder_path, name), "wb") as f:
                    f.write(data)

            osz_md5s = osu_db.get_osz_md5s(osz_path)
            folder_md5s = osu_db.get_local_folder_md5s(folder_path)
            self.assertEqual(len(osz_md5s), 3)
            self.assertEqual(len(folder_md5s), 3)

            # Strictly keeps only target difficulty in the collection
            filtered = osu_db.select_matching_md5s(osz_md5s, {md5_extra})
            self.assertEqual(filtered, [md5_extra])

            # Falls back to all difficulties if collection hash is stale / missing
            fallback = osu_db.select_matching_md5s(folder_md5s, {"0" * 32})
            self.assertEqual(set(fallback), set(folder_md5s))
            self.assertIn(md5_easy, fallback)


class TestCollectorApi(unittest.TestCase):
    def test_extract_collection_id(self):
        self.assertEqual(collector_api.extract_collection_id("44"), "44")
        self.assertEqual(
            collector_api.extract_collection_id("https://osucollector.com/collections/12345"),
            "12345",
        )
        self.assertEqual(
            collector_api.extract_collection_id(
                "https://osucollector.com/users/999/collections/456?tab=maps"
            ),
            "456",
        )
        self.assertIsNone(collector_api.extract_collection_id("not-a-collection"))

    def test_parse_collection_payload_handles_null_name_and_checksums(self):
        payload = {
            "name": None,
            "beatmapCount": 2,
            "unsubmittedBeatmapCount": 0,
            "beatmapsets": [
                {
                    "id": 20949,
                    "beatmaps": [
                        {"id": 73066, "checksum": "E85D53EFFDD9495CAED847A6959DF22D"}
                    ],
                }
            ],
            "unknownChecksums": ["deadbeef" * 4],
        }
        coll, missing = collector_api.parse_collection_payload("44", payload)
        self.assertEqual(coll.name, "Unknown Collection")
        self.assertEqual(len(coll.beatmapsets), 1)
        self.assertEqual(
            coll.beatmapsets[0].target_checksums,
            {"e85d53effdd9495caed847a6959df22d"},
        )
        self.assertEqual(coll.unknown_checksums, ["deadbeef" * 4])
        self.assertEqual(missing, 1)

    def test_get_collection_info_paginates_beatmapsv2(self):
        base_resp = MagicMock()
        base_resp.json.return_value = {
            "name": "Big Coll",
            "beatmapCount": 2,
            "unsubmittedBeatmapCount": 0,
            "beatmapsets": [
                {"id": 100, "beatmaps": [{"id": 1, "checksum": "a" * 32}]}
            ],
        }
        page_resp = MagicMock()
        page_resp.json.return_value = {
            "hasMore": False,
            "nextPageCursor": None,
            "beatmaps": [
                {"beatmapset_id": 200, "id": 2, "checksum": "b" * 32},
            ],
        }

        session = MagicMock()
        session.get.side_effect = [base_resp, page_resp]

        coll = collector_api.get_collection_info("999", session=session)
        self.assertIsNotNone(coll)
        self.assertEqual(coll.name, "Big Coll")
        self.assertEqual({s.beatmapset_id for s in coll.beatmapsets}, {100, 200})
        self.assertEqual(session.get.call_count, 2)

    def test_parse_collection_filters_and_matches(self):
        url = (
            "https://osucollector.com/collections/16268/Flow-aim-(streams)"
            "?search=stream&stars=7.5%2C11&bpm=150%2C310&status=any"
        )
        flt = collector_api.parse_collection_filters(url)
        self.assertTrue(flt.is_active)
        self.assertEqual(flt.stars_min, 7.5)
        self.assertEqual(flt.stars_max, 11.0)
        self.assertEqual(flt.bpm_min, 150.0)
        self.assertEqual(flt.bpm_max, 310.0)
        self.assertEqual(flt.statuses, set())
        self.assertEqual(flt.search, "stream")

        good_bm = {
            "id": 1,
            "beatmapset_id": 10,
            "difficulty_rating": 8.1,
            "bpm": 200,
            "status": "ranked",
            "mode": "osu",
            "version": "Stream Practice",
            "beatmapset": {"artist": "Artist", "title": "Song", "creator": "Mapper"},
        }
        low_sr_bm = {**good_bm, "difficulty_rating": 7.2}
        high_bpm_bm = {**good_bm, "bpm": 320}
        wrong_search_bm = {**good_bm, "version": "Jump Practice"}

        self.assertTrue(collector_api.matches_filter(good_bm, flt))
        self.assertFalse(collector_api.matches_filter(low_sr_bm, flt))
        self.assertFalse(collector_api.matches_filter(high_bpm_bm, flt))
        self.assertFalse(collector_api.matches_filter(wrong_search_bm, flt))

    def test_get_collection_info_applies_url_filters(self):
        base_resp = MagicMock()
        base_resp.json.return_value = {
            "name": "Flow aim (streams)",
            "beatmapCount": 2,
            "unsubmittedBeatmapCount": 0,
            "beatmapsets": [
                {"id": 100, "beatmaps": [{"id": 1, "checksum": "a" * 32}]},
                {"id": 200, "beatmaps": [{"id": 2, "checksum": "b" * 32}]},
            ],
            "unknownChecksums": ["c" * 32],
        }
        v2_resp = MagicMock()
        v2_resp.json.return_value = {
            "hasMore": False,
            "nextPageCursor": None,
            "beatmaps": [
                {
                    "beatmapset_id": 100,
                    "id": 1,
                    "checksum": "a" * 32,
                    "difficulty_rating": 6.9,
                    "bpm": 180,
                    "status": "ranked",
                },
                {
                    "beatmapset_id": 200,
                    "id": 2,
                    "checksum": "b" * 32,
                    "difficulty_rating": 8.2,
                    "bpm": 200,
                    "status": "ranked",
                },
            ],
        }

        session = MagicMock()
        session.get.side_effect = [base_resp, v2_resp]

        flt = collector_api.parse_collection_filters(
            "https://osucollector.com/collections/16268?stars=7.5%2C11&bpm=150%2C310&status=any"
        )
        coll = collector_api.get_collection_info(
            "16268", session=session, collection_filter=flt
        )
        self.assertIsNotNone(coll)
        self.assertEqual([s.beatmapset_id for s in coll.beatmapsets], [200])
        self.assertEqual(coll.beatmapsets[0].target_checksums, {"b" * 32})
        self.assertEqual(coll.unknown_checksums, [])


class TestMirrorsAndClient(unittest.TestCase):
    def test_parse_content_disposition_filename(self):
        self.assertEqual(
            mirrors.parse_content_disposition_filename(
                'attachment; filename="12345 Test: Map?.osz"', 12345
            ),
            "12345 Test_ Map_.osz",
        )
        self.assertEqual(
            mirrors.parse_content_disposition_filename(
                "attachment; filename=12345.osz; size=100", 12345
            ),
            "12345.osz",
        )
        self.assertEqual(
            mirrors.parse_content_disposition_filename(
                "attachment; filename*=UTF-8''../../evil%20map", 12345
            ),
            "evil map.osz",
        )

    def test_probe_mirror_rejects_403_and_404(self):
        with patch("downloader.mirrors.requests.get") as mock_get:
            for code in (403, 404, 500):
                resp = MagicMock(
                    status_code=code,
                    headers={"content-type": "application/json"},
                    __enter__=lambda s: s,
                    __exit__=lambda s, *a: False,
                )
                mock_get.return_value = resp
                self.assertIsNone(mirrors._probe_mirror("https://example.com/d/1"))

            html_resp = MagicMock(
                status_code=200,
                headers={"content-type": "text/html; charset=utf-8"},
                __enter__=lambda s: s,
                __exit__=lambda s, *a: False,
            )
            mock_get.return_value = html_resp
            self.assertIsNone(mirrors._probe_mirror("https://example.com/d/1"))

            ok_resp = MagicMock(
                status_code=200,
                headers={"content-type": "application/octet-stream"},
                __enter__=lambda s: s,
                __exit__=lambda s, *a: False,
            )
            mock_get.return_value = ok_resp
            self.assertIsNotNone(mirrors._probe_mirror("https://example.com/d/1"))

    def test_download_beatmap_falls_back_on_error_and_invalid_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_bytes = io.BytesIO()
            with zipfile.ZipFile(zip_bytes, "w") as z:
                z.writestr("map.osu", b"osu file format v14")
            valid_osz = zip_bytes.getvalue()

            bad_resp = MagicMock(
                status_code=404,
                headers={},
                __enter__=lambda s: s,
                __exit__=lambda s, *a: False,
            )
            corrupt_resp = MagicMock(
                status_code=200,
                headers={"content-type": "application/octet-stream", "content-length": "5"},
                iter_content=lambda chunk_size=8192: [b"notaz"],
                __enter__=lambda s: s,
                __exit__=lambda s, *a: False,
            )
            good_resp = MagicMock(
                status_code=200,
                headers={
                    "content-type": "application/octet-stream",
                    "content-disposition": 'attachment; filename="777 Good.osz"',
                    "content-length": str(len(valid_osz)),
                },
                iter_content=lambda chunk_size=8192: [valid_osz],
                __enter__=lambda s: s,
                __exit__=lambda s, *a: False,
            )

            test_mirrors = [
                {"name": "M1", "url": "https://m1/{id}"},
                {"name": "M2", "url": "https://m2/{id}"},
                {"name": "M3", "url": "https://m3/{id}"},
            ]

            with patch.object(
                mirrors.requests.Session,
                "get",
                side_effect=[bad_resp, corrupt_resp, good_resp],
            ):
                result = mirrors.download_beatmap(
                    777, tmp, test_mirrors[0], mirrors=test_mirrors
                )

            self.assertIsNotNone(result)
            self.assertTrue(os.path.exists(result))
            self.assertTrue(result.endswith("777 Good.osz"))
            # Ensure no .part files remain
            self.assertEqual(
                [f for f in os.listdir(tmp) if f.endswith(".part")],
                [],
            )

    def test_mirror_session_cooldown_429_and_promotion(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_bytes = io.BytesIO()
            with zipfile.ZipFile(zip_bytes, "w") as z:
                z.writestr("map.osu", b"osu file format v14")
            valid_osz = zip_bytes.getvalue()

            rate_limited = MagicMock(
                status_code=429,
                headers={"Retry-After": "3600"},
                __enter__=lambda s: s,
                __exit__=lambda s, *a: False,
            )
            not_found = MagicMock(
                status_code=404,
                headers={},
                __enter__=lambda s: s,
                __exit__=lambda s, *a: False,
            )

            def make_ok(filename):
                return MagicMock(
                    status_code=200,
                    headers={
                        "content-type": "application/octet-stream",
                        "content-disposition": f'attachment; filename="{filename}"',
                        "content-length": str(len(valid_osz)),
                    },
                    iter_content=lambda chunk_size=8192: [valid_osz],
                    __enter__=lambda s: s,
                    __exit__=lambda s, *a: False,
                )

            test_mirrors = [
                {"name": "BeatConnect", "url": "https://bc/{id}"},
                {"name": "Nerinyan", "url": "https://nn/{id}"},
                {"name": "Sayobot", "url": "https://sb/{id}"},
            ]

            with patch.object(
                mirrors.requests.Session,
                "get",
                side_effect=[
                    rate_limited,
                    not_found,
                    make_ok("100 First.osz"),
                    not_found,
                    make_ok("200 Second.osz"),
                ],
            ) as mock_get:
                with mirrors.MirrorDownloadSession(
                    test_mirrors[0], mirrors=test_mirrors
                ) as dl:
                    first = dl.download_beatmap(100, tmp)
                    self.assertIsNotNone(first)
                    # BeatConnect is on cooldown, so it is skipped on map 200
                    self.assertNotIn(
                        "BeatConnect",
                        [m["name"] for m in dl.get_candidates()],
                    )
                    second = dl.download_beatmap(200, tmp)
                    self.assertIsNotNone(second)
                    self.assertEqual(mock_get.call_count, 5)

                    # Once BeatConnect's cooldown expires, it automatically returns to #1
                    dl._cooldown_until["BeatConnect"] = 0.0
                    self.assertEqual(dl.active_mirror["name"], "BeatConnect")

    def test_find_cached_osz(self):
        with tempfile.TemporaryDirectory() as tmp:
            corrupt = os.path.join(tmp, "4622 corrupt.osz")
            with open(corrupt, "wb") as f:
                f.write(b"bad")
            self.assertIsNone(mirrors.find_cached_osz(tmp, 4622))

            good = os.path.join(tmp, "4622 Beautiful Day.osz")
            with zipfile.ZipFile(good, "w") as z:
                z.writestr("map.osu", b"osu")
            self.assertEqual(mirrors.find_cached_osz(tmp, 4622), good)

    def test_get_installed_beatmapsets_and_config_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "12345 Artist - Song"))
            os.makedirs(os.path.join(tmp, "not-a-map"))
            installed = osu_client.get_installed_beatmapsets(tmp)
            self.assertEqual(list(installed.keys()), ["12345"])

        self.assertTrue(os.path.isdir(config.get_app_dir()))


if __name__ == "__main__":
    unittest.main()
