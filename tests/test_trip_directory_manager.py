import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from src.integrations.filesystem import TripDirectoryManager
from src.models import CommandTrip, EmailData, LetterType


class TestTripDirectoryManager(unittest.TestCase):

    def _make_manager(self, base_path: Path, current_year: int = 2026) -> TripDirectoryManager:
        settings = SimpleNamespace(trips_base_path=str(base_path))
        fake_datetime = type(
            '_FakeDateTime',
            (datetime,),
            {'now': classmethod(lambda cls, tz=None: datetime(current_year, 12, 23))},
        )
        with patch('src.integrations.filesystem.trip_directory_manager.datetime', fake_datetime):
            return TripDirectoryManager(settings=settings)

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)
        self.manager = self._make_manager(self.tmpdir, current_year=2026)

    def tearDown(self):
        self._tmp.cleanup()

    def _make_trip(
        self,
        order_number: str = "01-01-2026-1/К",
        start: datetime = datetime(2026, 1, 10),
        end: datetime = datetime(2026, 1, 15),
        letter_type: LetterType = LetterType.NEW,
        recieved: datetime = datetime(2026, 1, 1),
        message_id: str = "msg-1",
    ) -> CommandTrip:
        return CommandTrip(
            email_data=EmailData(
                message_id=message_id,
                subject="Test",
                sender="test@example.com",
                body="Test body",
                received_date=recieved,
                msg_type="IPM.Note",
            ),
            start_date=start,
            end_date=end,
            order_date=datetime(2026, 1, 1),
            order_number=order_number,
            location="Москва",
            purpose="Цель",
            letter_type=letter_type,
        )

    def _dirs(self, root: Path):
        return sorted(
            d.name for d in root.iterdir()
            if d.is_dir() and TripDirectoryManager.DIR_PATTERN.match(d.name)
        )

    # --- защита от дубликатов ---

    def test_same_order_does_not_recreate_directory(self):
        """Повторный запуск с тем же приказом не создаёт новый каталог."""
        trip = self._make_trip(order_number="01-01-2026-1/К")

        self.manager.run([trip])
        dirs_after_first = self._dirs(self.tmpdir)
        self.assertEqual(len(dirs_after_first), 1)

        # Второй запуск с тем же письмом
        self.manager.run([trip])
        dirs_after_second = self._dirs(self.tmpdir)
        self.assertEqual(dirs_after_first, dirs_after_second)

    def test_same_order_with_changed_dates_does_not_recreate(self):
        """UPDATE-письмо с изменёнными датами не создаёт новый каталог."""
        new_trip = self._make_trip(
            order_number="01-01-2026-1/К",
            start=datetime(2026, 1, 10),
            end=datetime(2026, 1, 15),
            letter_type=LetterType.NEW,
            recieved=datetime(2026, 1, 1),
        )
        self.manager.run([new_trip])

        upd_trip = self._make_trip(
            order_number="01-01-2026-1/К",
            start=datetime(2026, 1, 12),
            end=datetime(2026, 1, 17),
            letter_type=LetterType.UPDATE,
            recieved=datetime(2026, 1, 6),
            message_id="msg-2",
        )
        self.manager.run([upd_trip])

        dirs = self._dirs(self.tmpdir)
        self.assertEqual(len(dirs), 1)
        self.assertEqual(dirs[0], "01_10.01.2026-15.01.2026 (01-01-2026-1_К)")

    def test_new_order_after_existing_gets_next_number(self):
        """Новый приказ получает следующий номер, существующий не трогается."""
        (self.tmpdir / "01_10.01.2026-15.01.2026 (01-01-2026-1_К)").mkdir()

        trip = self._make_trip(order_number="02-01-2026-2/К")
        self.manager.run([trip])

        dirs = self._dirs(self.tmpdir)
        self.assertIn("02_10.01.2026-15.01.2026 (02-01-2026-2_К)", dirs)
        self.assertIn("01_10.01.2026-15.01.2026 (01-01-2026-1_К)", dirs)

    def test_order_key_normalization(self):
        """Номер приказа нормализуется: слэш → '_', регистр не важен."""
        self.assertEqual(
            TripDirectoryManager._normalize_order_key("01-01-2026-1/К"),
            "01-01-2026-1_к",
        )
        self.assertEqual(
            TripDirectoryManager._normalize_order_key("01-01-2026-1_К"),
            "01-01-2026-1_к",
        )

    def test_two_new_same_order_in_one_run_creates_one_dir(self):
        """Два NEW-письма по одному приказу в одном запуске → один каталог."""
        t1 = self._make_trip(
            order_number="01-01-2026-1/К",
            recieved=datetime(2026, 1, 1),
            message_id="msg-1",
        )
        t2 = self._make_trip(
            order_number="01-01-2026-1/К",
            recieved=datetime(2026, 1, 2),
            message_id="msg-2",
        )
        self.manager.run([t1, t2])

        self.assertEqual(len(self._dirs(self.tmpdir)), 1)
        self.assertEqual(t1.sequence_number, 1)
        self.assertEqual(t2.sequence_number, 1)

    # --- командировки следующего года ---

    def test_next_year_trip_creates_dir_in_root(self):
        """Письмо о командировке следующего года сразу создаёт каталог в корне."""
        trip = self._make_trip(
            order_number="01-01-2027-1/К",
            start=datetime(2027, 2, 15),
            end=datetime(2027, 2, 20),
            recieved=datetime(2026, 12, 20),
        )
        self.manager.run([trip])

        dirs = self._dirs(self.tmpdir)
        self.assertEqual(dirs, ["01_15.02.2027-20.02.2027 (01-01-2027-1_К)"])
        self.assertTrue((self.tmpdir / dirs[0] / "отчетка").is_dir())
        self.assertEqual(trip.sequence_number, 1)

    def test_numbering_is_independent_for_each_year(self):
        """У 2026 и 2027 годов своя нумерация."""
        (self.tmpdir / "01_10.01.2026-15.01.2026 (01-01-2026-1_К)").mkdir()

        trip_2027 = self._make_trip(
            order_number="01-01-2027-1/К",
            start=datetime(2027, 2, 15),
            end=datetime(2027, 2, 20),
            recieved=datetime(2026, 12, 20),
            message_id="msg-2027",
        )
        trip_2026 = self._make_trip(
            order_number="02-01-2026-2/К",
            start=datetime(2026, 3, 10),
            end=datetime(2026, 3, 15),
            recieved=datetime(2026, 12, 21),
            message_id="msg-2026",
        )
        self.manager.run([trip_2027, trip_2026])

        self.assertEqual(trip_2027.sequence_number, 1)
        self.assertEqual(trip_2026.sequence_number, 2)
        dirs = self._dirs(self.tmpdir)
        self.assertIn("01_15.02.2027-20.02.2027 (01-01-2027-1_К)", dirs)
        self.assertIn("02_10.03.2026-15.03.2026 (02-01-2026-2_К)", dirs)

        # Следующая командировка 2027 года получит 02
        trip_2027_next = self._make_trip(
            order_number="02-01-2027-2/К",
            start=datetime(2027, 4, 1),
            end=datetime(2027, 4, 3),
            recieved=datetime(2026, 12, 22),
            message_id="msg-2027-2",
        )
        self.manager.run([trip_2027_next])
        self.assertEqual(trip_2027_next.sequence_number, 2)

    def test_same_order_next_year_does_not_recreate(self):
        """Повторный запуск для будущего года не создаёт дубль."""
        trip = self._make_trip(
            order_number="01-01-2027-1/К",
            start=datetime(2027, 2, 15),
            end=datetime(2027, 2, 20),
            recieved=datetime(2026, 12, 20),
        )
        self.manager.run([trip])
        self.manager.run([trip])
        self.assertEqual(len(self._dirs(self.tmpdir)), 1)

    def test_year_after_next_is_skipped(self):
        """Командировка через два года пока не создаёт каталог."""
        trip = self._make_trip(
            order_number="01-01-2028-1/К",
            start=datetime(2028, 2, 15),
            end=datetime(2028, 2, 20),
            recieved=datetime(2026, 12, 20),
        )
        self.manager.run([trip])
        self.assertEqual(self._dirs(self.tmpdir), [])

    # --- архивация при наступлении нового года ---

    def test_on_new_year_previous_year_archived_and_current_stays_in_root(self):
        """
        При наступлении 2027 года папки 2026 переезжают в 2026/,
        а заранее созданная папка 2027 остаётся в корне.
        """
        dir_2026 = self.tmpdir / "01_10.01.2026-15.01.2026 (01-01-2026-1_К)"
        dir_2027 = self.tmpdir / "01_15.02.2027-20.02.2027 (01-01-2027-1_К)"
        dir_2026.mkdir()
        dir_2027.mkdir()

        manager_2027 = self._make_manager(self.tmpdir, current_year=2027)

        self.assertFalse(dir_2026.exists())
        self.assertTrue((self.tmpdir / "2026" / dir_2026.name).is_dir())
        self.assertTrue(dir_2027.is_dir())

        # Новая командировка 2027 года продолжает нумерацию с учётом оставшейся папки
        new_trip = self._make_trip(
            order_number="02-01-2027-2/К",
            start=datetime(2027, 4, 1),
            end=datetime(2027, 4, 3),
            recieved=datetime(2027, 1, 10),
        )
        manager_2027.run([new_trip])
        self.assertEqual(new_trip.sequence_number, 2)
        self.assertIn(
            "02_01.04.2027-03.04.2027 (02-01-2027-2_К)",
            self._dirs(self.tmpdir),
        )


if __name__ == "__main__":
    unittest.main()
