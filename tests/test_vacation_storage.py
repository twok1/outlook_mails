import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.integrations.filesystem.vacation_storage import VacationStorage
from src.models import VacationData, VacationSubstitute


class TestVacationStorage(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)
        self.storage = VacationStorage(settings=SimpleNamespace(data_path=self.tmpdir))
        self.file = self.tmpdir / 'vacations.json'

    def tearDown(self):
        self._tmp.cleanup()

    def _vacation(self, email_id='mail-1', person='Иванов Иван'):
        return VacationData(
            email_id=email_id,
            main_person=person,
            main_position='Инженер',
            main_dates=['с 10.01.2024 по 15.01.2024'],
            substitutes=[
                VacationSubstitute(person='Петров Пётр', dates=['с 10.01.2024 по 15.01.2024'])
            ],
        )

    def test_creates_empty_storage_on_init(self):
        self.assertTrue(self.file.exists())
        self.assertEqual(
            json.loads(self.file.read_text(encoding='utf-8')),
            {'vacations': []},
        )

    def test_save_vacations_persists_data(self):
        self.storage.save_vacations([self._vacation()])
        data = json.loads(self.file.read_text(encoding='utf-8'))
        self.assertEqual(len(data['vacations']), 1)
        entry = data['vacations'][0]
        self.assertEqual(entry['email_id'], 'mail-1')
        self.assertEqual(entry['main_person'], 'Иванов Иван')
        self.assertEqual(entry['substitutes'][0]['person'], 'Петров Пётр')

    def test_save_empty_list_does_nothing(self):
        before = self.file.read_text(encoding='utf-8')
        self.storage.save_vacations([])
        self.assertEqual(self.file.read_text(encoding='utf-8'), before)

    def test_duplicates_by_email_id_are_skipped(self):
        self.storage.save_vacations([self._vacation('mail-1')])
        self.storage.save_vacations([
            self._vacation('mail-1', person='Другой'),
            self._vacation('mail-2', person='Второй'),
            self._vacation('mail-2', person='Дубль в той же пачке'),
        ])
        data = json.loads(self.file.read_text(encoding='utf-8'))
        self.assertEqual([v['email_id'] for v in data['vacations']], ['mail-1', 'mail-2'])
        self.assertEqual(data['vacations'][0]['main_person'], 'Иванов Иван')
        self.assertEqual(data['vacations'][1]['main_person'], 'Второй')

    def test_save_adds_vacations_key_if_missing(self):
        self.file.write_text('{}', encoding='utf-8')
        self.storage.save_vacations([self._vacation()])
        data = json.loads(self.file.read_text(encoding='utf-8'))
        self.assertEqual(len(data['vacations']), 1)

    def test_corrupted_json_raises(self):
        self.file.write_text('broken', encoding='utf-8')
        with self.assertRaises(Exception):
            self.storage.save_vacations([self._vacation()])
        self.assertEqual(self.file.read_text(encoding='utf-8'), 'broken')


if __name__ == '__main__':
    unittest.main()
