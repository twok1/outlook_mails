import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from src.integrations.filesystem.error_archive import ErrorArchive
from src.models import EmailData


class TestErrorArchive(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)
        self.archive = ErrorArchive(settings=SimpleNamespace(data_path=self.tmpdir))

    def tearDown(self):
        self._tmp.cleanup()

    def _message(self, message_id='msg-1'):
        return EmailData(
            message_id=message_id,
            subject='Тема письма',
            sender='sender@example.com',
            body='Тело письма',
            received_date=datetime(2024, 1, 1, 10, 0),
            msg_type='IPM.Note',
        )

    def test_save_writes_json_to_parser_error_folder(self):
        path = self.archive.save('trip_parser', self._message(), 'ValueError: bad body')
        self.assertEqual(path.parent, self.tmpdir / 'errors' / 'trip_parser')
        self.assertTrue(path.exists())
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['parser'], 'trip_parser')
        self.assertEqual(data['message_id'], 'msg-1')
        self.assertEqual(data['subject'], 'Тема письма')
        self.assertEqual(data['sender'], 'sender@example.com')
        self.assertEqual(data['received_date'], '2024-01-01T10:00:00')
        self.assertEqual(data['msg_type'], 'IPM.Note')
        self.assertEqual(data['reason'], 'ValueError: bad body')
        self.assertEqual(data['body'], 'Тело письма')
        self.assertIn('saved_at', data)

    def test_different_parsers_have_different_folders(self):
        self.archive.save('trip_parser', self._message(), 'err1')
        self.archive.save('absence_parser', self._message(), 'err2')
        self.assertTrue((self.tmpdir / 'errors' / 'trip_parser').is_dir())
        self.assertTrue((self.tmpdir / 'errors' / 'absence_parser').is_dir())

    def test_unsafe_message_id_is_sanitized(self):
        path = self.archive.save(
            'trip_parser',
            self._message('AAMk+abc/def=='),
            'err',
        )
        self.assertEqual(path.name, 'AAMk_abc_def__.json')

    def test_repeated_save_overwrites_same_file(self):
        path1 = self.archive.save('trip_parser', self._message(), 'err1')
        path2 = self.archive.save('trip_parser', self._message(), 'err2')
        self.assertEqual(path1, path2)
        data = json.loads(path2.read_text(encoding='utf-8'))
        self.assertEqual(data['reason'], 'err2')


if __name__ == '__main__':
    unittest.main()
