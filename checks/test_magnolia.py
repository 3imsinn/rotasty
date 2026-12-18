import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from Magnolia import check_export


class DefinitionsTests(unittest.TestCase):
    def test_allowed(self):
        check_export("Severity,Message\n")
        check_export("Severity,Message\nMINOR,mentions MAJOR\nDEPRECATED,old\n")

    def test_blocking(self):
        for level in ("SEVERE", "MAJOR"):
            with self.subTest(level=level), self.assertRaisesRegex(AssertionError, "1 " + level):
                check_export("\ufeffName;Problem severity\nx;MINOR\ny;" + level.lower())

    def test_unreadable(self):
        for data in ("", "<html>Login</html>", "Severity\nUNKNOWN", "Name,Severity\nx"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                check_export(data)
