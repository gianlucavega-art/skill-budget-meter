"""Esempio per copertura.py: due funzioni piccole, una provata solo in parte."""
import sys


def conta(testo):
    return len(testo.split())


def media(numeri):
    if not numeri:
        return 0.0
    return sum(numeri) / len(numeri)


if __name__ == "__main__":
    print(conta(" ".join(sys.argv[1:])))
