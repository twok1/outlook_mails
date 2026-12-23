import unittest
from datetime import datetime
from unittest.mock import Mock

from src.integrations.outlook.email_reader import EmailReader
from src.models.dataclasses import EmailData


class TestEmailReader(unittest.TestCase):

    def setUp(self):
        self.mock_outlook = Mock()
        self.mock_account = Mock()
        self.mock_outlook.outlook = self.mock_account
        self.reader = EmailReader(self.mock_outlook)
        self.query = Mock(name="query")

    def _message(self, msg_id="msg1", subject="Тема", body="Тело", dt=None, item_class="IPM.Note"):
        msg = Mock()
        msg.id = msg_id
        msg.subject = subject
        msg.sender = Mock(email_address="sender@example.com")
        msg.text_body = body
        msg.datetime_received = dt or datetime(2024, 1, 1, 10, 0, 0)
        msg.item_class = item_class
        return msg

    def test_run_passes_query_and_returns_email_data(self):
        msg = self._message()
        self.mock_account.inbox.filter.return_value = [msg]
        result = self.reader.run(self.query)
        self.mock_account.inbox.filter.assert_called_once_with(self.query)
        self.assertEqual(len(result), 1)
        self.assertIsInstance(result[0], EmailData)
        self.assertEqual(result[0].message_id, "msg1")

    def test_run_with_no_matching_messages(self):
        self.mock_account.inbox.filter.return_value = []
        result = self.reader.run(self.query)
        self.assertEqual(result, [])
        self.mock_account.inbox.filter.assert_called_once_with(self.query)

    def test_process_to_emaildata(self):
        msg1 = self._message(
            "msg1", "Subject 1", "Body 1",
            datetime(2024, 1, 1, 10, 0, 0), "IPM.Note",
        )
        msg2 = self._message(
            "msg2", "Subject 2", "Body 2",
            datetime(2024, 1, 2, 10, 0, 0), "IPM.Schedule.Meeting.Request",
        )
        result = self.reader._process_to_emaildata([msg1, msg2])
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].message_id, "msg1")
        self.assertEqual(result[0].subject, "Subject 1")
        self.assertEqual(result[0].sender, "sender@example.com")
        self.assertEqual(result[0].body, "Body 1")
        self.assertEqual(result[0].received_date, datetime(2024, 1, 1, 10, 0, 0))
        self.assertEqual(result[0].msg_type, "IPM.Note")
        self.assertEqual(result[1].message_id, "msg2")
        self.assertEqual(result[1].msg_type, "IPM.Schedule.Meeting.Request")

    def test_process_to_emaildata_empty_list(self):
        self.assertEqual(self.reader._process_to_emaildata([]), [])


if __name__ == "__main__":
    unittest.main()
