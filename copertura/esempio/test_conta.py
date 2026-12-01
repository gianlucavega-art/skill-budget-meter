"""Test d'esempio per conta.py: si lancia da solo oppure attraverso copertura.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # la cartella del test, anche con -I
import conta


class Prove(unittest.TestCase):
    def test_conta(self):
        self.assertEqual(conta.conta("uno due tre"), 3)

    def test_media(self):
        self.assertEqual(conta.media([2, 4]), 3.0)


if __name__ == "__main__":
    unittest.main()
