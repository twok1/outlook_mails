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


if __name__ == '__main__':
    unittest.main()
