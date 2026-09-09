# Plik: subiekt_agent/app/repositories/stock_sql.py
"""
Wyrazenie SQL liczace stan dostepny towaru.

Osobny modul, bo `product_repository` ciagnie za soba `BaseRepository` -> `win32com`,
a to zapytanie chcemy miec pokryte testem dzialajacym bez Subiekta i bez COM
(patrz `tests/test_stock_sql.py`).
"""


def available_stock_sql(product_alias: str, mag_id: int = 1) -> str:
    """
    Zwraca wyrazenie SQL liczace stan dostepny dla wiersza kartoteki `product_alias`.

    Towar zwykly: stan minus rezerwacje z `tw_Stan`. Komplet (`tw_Rodzaj = 8`): ile
    kompletow da sie zlozyc ze stanow skladnikow — ta sama regula, co w `get_bulk_stock`,
    tylko wyrazona podzapytaniem zamiast CTE, zeby dalo sie ja wkleic do dowolnego SELECT-a.
    `NULLIF` chroni przed dzieleniem przez zero, gdy komplet ma skladnik z iloscia 0.

    Stan skladnika liczy `OUTER APPLY`, a nie podzapytanie skalarne wpisane wprost
    w `MIN(FLOOR(...))`. SQL Server odrzuca agregat nalozony na wyrazenie zawierajace
    podzapytanie ("Cannot perform an aggregate function on an expression containing
    an aggregate or a subquery") — `APPLY` zamienia je na zwykla kolumne, na ktorej
    `MIN` juz wolno pracowac. `get_bulk_stock` rozwiazuje to samo CTE-ka.
    """
    return f"""
        CASE WHEN {product_alias}.tw_Rodzaj = 8 THEN
            ISNULL((
                SELECT MIN(FLOOR(ISNULL(sk.Stan, 0) / NULLIF(k.kpl_Liczba, 0)))
                FROM tw_Komplet k
                OUTER APPLY (
                    SELECT SUM(s.st_Stan - s.st_StanRez) AS Stan
                    FROM tw_Stan s
                    WHERE s.st_TowId = k.kpl_IdSkladnik AND s.st_MagId = {int(mag_id)}
                ) sk
                WHERE k.kpl_IdKomplet = {product_alias}.tw_Id
            ), 0)
        ELSE
            ISNULL((
                SELECT SUM(s.st_Stan - s.st_StanRez)
                FROM tw_Stan s
                WHERE s.st_TowId = {product_alias}.tw_Id AND s.st_MagId = {int(mag_id)}
            ), 0)
        END
    """
