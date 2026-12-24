import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.core.mail_routes import (
    MailRoute,
    get_routes,
    trip_query,
    vacation_query,
)


class TestMailRoutes(unittest.TestCase):

    def _call_get_routes(self):
        connector = Mock(name='connector')
        settings = Mock(name='settings')
        trip_parser = object()
        absence_parser = object()
        trip_processor = object()
        vacation_processor = object()
        dir_manager = Mock(name='dir_manager')
        reminder_calculator = Mock(name='reminder_calculator')
        reminder_manager = Mock(name='reminder_manager')
        vacation_storage = Mock(name='vacation_storage')
        calendar_manager = Mock(name='calendar_manager')
        event_storage = Mock(name='event_storage')

        with (
            patch('src.core.mail_routes.TripEmailParser', return_value=trip_parser),
            patch('src.core.mail_routes.AbsenceMailParser', return_value=absence_parser),
            patch('src.core.mail_routes.CommandTripProcessor', return_value=trip_processor) as mock_trip_processor,
            patch('src.core.mail_routes.VacationProcessor', return_value=vacation_processor) as mock_vacation_processor,
            patch('src.core.mail_routes.TripDirectoryManager', return_value=dir_manager) as mock_dir_manager,
            patch('src.core.mail_routes.ReminderCalculator', return_value=reminder_calculator) as mock_calculator,
            patch('src.core.mail_routes.ReminderManager', return_value=reminder_manager) as mock_reminder_manager,
            patch('src.core.mail_routes.VacationStorage', return_value=vacation_storage) as mock_vacation_storage,
            patch('src.core.mail_routes.OutlookCalendarManager', return_value=calendar_manager) as mock_calendar_manager,
            patch('src.core.mail_routes.CalendarEventStorage', return_value=event_storage) as mock_event_storage,
        ):
            routes = get_routes(outlook_connector=connector, settings=settings)

        return SimpleNamespace(
            routes=routes,
            connector=connector,
            settings=settings,
            trip_parser=trip_parser,
            absence_parser=absence_parser,
            trip_processor=trip_processor,
            vacation_processor=vacation_processor,
            dir_manager=dir_manager,
            reminder_calculator=reminder_calculator,
            reminder_manager=reminder_manager,
            vacation_storage=vacation_storage,
            calendar_manager=calendar_manager,
            event_storage=event_storage,
            mock_trip_processor=mock_trip_processor,
            mock_vacation_processor=mock_vacation_processor,
            mock_dir_manager=mock_dir_manager,
            mock_calculator=mock_calculator,
            mock_reminder_manager=mock_reminder_manager,
            mock_vacation_storage=mock_vacation_storage,
            mock_calendar_manager=mock_calendar_manager,
            mock_event_storage=mock_event_storage,
        )

    def test_returns_two_routes(self):
        ctx = self._call_get_routes()
        self.assertEqual(len(ctx.routes), 2)
        self.assertTrue(all(isinstance(r, MailRoute) for r in ctx.routes))

    def test_trip_route_wiring(self):
        ctx = self._call_get_routes()
        route = ctx.routes[0]
        self.assertIs(route.query, trip_query)
        self.assertIs(route.parser, ctx.trip_parser)
        self.assertIs(route.processor, ctx.trip_processor)
        ctx.mock_dir_manager.assert_called_once_with(settings=ctx.settings)
        ctx.mock_calculator.assert_called_once_with(settings=ctx.settings)
        ctx.mock_reminder_manager.assert_called_once_with(outlook=ctx.connector)
        ctx.mock_trip_processor.assert_called_once_with(
            dir_manager=ctx.dir_manager,
            reminder_calculator=ctx.reminder_calculator,
            reminder_manager=ctx.reminder_manager,
        )

    def test_vacation_route_wiring(self):
        ctx = self._call_get_routes()
        route = ctx.routes[1]
        self.assertIs(route.query, vacation_query)
        self.assertIs(route.parser, ctx.absence_parser)
        self.assertIs(route.processor, ctx.vacation_processor)
        ctx.mock_vacation_storage.assert_called_once_with(settings=ctx.settings)
        ctx.mock_calendar_manager.assert_called_once_with(outlook=ctx.connector)
        ctx.mock_event_storage.assert_called_once_with(settings=ctx.settings)
        ctx.mock_vacation_processor.assert_called_once_with(
            vacation_storage=ctx.vacation_storage,
            calendar_manager=ctx.calendar_manager,
            event_storage=ctx.event_storage,
        )

    def test_queries_are_exchangelib_q_objects(self):
        from exchangelib import Q
        self.assertIsInstance(trip_query, Q)
        self.assertIsInstance(vacation_query, Q)


if __name__ == '__main__':
    unittest.main()
