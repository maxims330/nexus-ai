"""NEXUS DEV — silnik AutoNaprawy i Samorozwoju.

Moduły serwerowe. Katalog jest wykluczony z APK (buildozer.spec:
source.exclude_dirs zawiera nexus_dev).

Zasada nadrzędna: silnik przygotowuje i testuje zmianę, ale nie wprowadza
jej do main ani na produkcję. Każda zmiana wymaga jawnego zatwierdzenia
przez użytkownika i jest wykonywana w izolowanym katalogu roboczym.
"""

from nexus_dev.manager import DevEngine, get_dev_engine

__all__ = ["DevEngine", "get_dev_engine"]
