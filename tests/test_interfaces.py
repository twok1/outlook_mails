import unittest

from src.core.interfaces import BaseMailParser, BaseMailProcessor


class TestInterfaces(unittest.TestCase):

    def test_abstract_classes_cannot_be_instantiated(self):
        with self.assertRaises(TypeError):
            BaseMailParser()
        with self.assertRaises(TypeError):
            BaseMailProcessor()

    def test_concrete_subclasses(self):
        class Parser(BaseMailParser):
            def run(self, items):
                return [item.upper() for item in items]

        class Processor(BaseMailProcessor):
            def process(self, items):
                self.processed = items

        self.assertEqual(Parser().run(['a', 'b']), ['A', 'B'])
        processor = Processor()
        result = processor.process([1, 2])
        self.assertIsNone(result)
        self.assertEqual(processor.processed, [1, 2])
        self.assertEqual(Parser().name, 'Parser')
        self.assertEqual(processor.name, 'Processor')

    def test_real_handlers_have_unique_class_names(self):
        from src.parsers import TripEmailParser, VacationMailParser, AbsenceMailParser
        from src.processors import CommandTripProcessor, VacationProcessor

        classes = [
            TripEmailParser,
            VacationMailParser,
            AbsenceMailParser,
            CommandTripProcessor,
            VacationProcessor,
        ]
        # name — свойство базового класса, ему не нужен __init__
        names = [object.__new__(cls).name for cls in classes]
        self.assertEqual(names, [cls.__name__ for cls in classes])
        self.assertEqual(len(names), len(set(names)))


if __name__ == '__main__':
    unittest.main()
