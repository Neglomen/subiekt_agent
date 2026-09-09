"""
Testy wyrazenia SQL liczacego stan dostepny (`available_stock_sql`).

Sprawdzamy ksztalt zapytania, nie wynik — do wyniku potrzebny jest Subiekt i COM.
Powod jest konkretny: 0.13.0 wyszlo z `MIN(FLOOR(...podzapytanie...))`, ktore SQL Server
odrzuca ("Cannot perform an aggregate function on an expression containing an aggregate
or a subquery"). Kazde wyszukanie towaru konczylo sie wtedy bledem SQL, a `search()`
polykal wyjatek i oddawal pusta liste — w interfejsie wygladalo to jak "brak wynikow",
nie jak awaria. Bez odpalenia zapytania na bazie nie bylo tego widac, wiec regule
kodujemy tutaj.
"""
import pytest

from app.repositories.stock_sql import available_stock_sql

AGREGATY = ("MIN", "MAX", "SUM", "AVG", "COUNT")


def _wnetrze_nawiasu(sql: str, otwarcie: int) -> str:
    """Tresc nawiasu zaczynajacego sie na pozycji `otwarcie` (z dopasowaniem zagniezdzen)."""
    poziom = 0
    for i in range(otwarcie, len(sql)):
        if sql[i] == "(":
            poziom += 1
        elif sql[i] == ")":
            poziom -= 1
            if poziom == 0:
                return sql[otwarcie + 1 : i]
    raise AssertionError("niedomkniety nawias w wygenerowanym SQL")


def _wywolania_agregatow(sql: str):
    """Zwraca pary (nazwa agregatu, tresc jego nawiasu) dla calego zapytania."""
    gorne = sql.upper()
    for nazwa in AGREGATY:
        szukaj_od = 0
        while True:
            poz = gorne.find(nazwa + "(", szukaj_od)
            if poz == -1:
                break
            szukaj_od = poz + 1
            poprzedni = gorne[poz - 1] if poz else " "
            # "NULLIF(" konczy sie na "IF(", a nie chcemy trafic w srodek innej nazwy
            if poprzedni.isalnum() or poprzedni == "_":
                continue
            yield nazwa, _wnetrze_nawiasu(sql, poz + len(nazwa))


@pytest.mark.parametrize("alias", ["t", "pi"])
def test_zaden_agregat_nie_opakowuje_podzapytania(alias):
    sql = available_stock_sql(alias)

    znalezione = list(_wywolania_agregatow(sql))
    assert znalezione, "test nic nie znalazl — zapytanie musi zawierac jakis agregat"

    for nazwa, wnetrze in znalezione:
        assert "SELECT" not in wnetrze.upper(), (
            f"{nazwa}(...) zawiera podzapytanie — SQL Server odrzuci cale zapytanie. "
            "Stan skladnika ma isc przez OUTER APPLY albo CTE, zeby agregat dostal kolumne."
        )


def test_wykrywa_zepsuta_wersje():
    """Straznik straznika: gdyby powyzszy test przestal cokolwiek wykrywac, milczalby."""
    zepsute = (
        "SELECT MIN(FLOOR(ISNULL((SELECT SUM(s.st_Stan) FROM tw_Stan s "
        "WHERE s.st_TowId = k.kpl_IdSkladnik), 0) / k.kpl_Liczba)) FROM tw_Komplet k"
    )
    trafienia = [w for _, w in _wywolania_agregatow(zepsute) if "SELECT" in w.upper()]
    assert trafienia, "detektor przepuscil dokladnie ten ksztalt, ktory wywrocil 0.13.0"


def test_stan_kompletu_liczony_przez_outer_apply():
    """Regula kompletu ma zostac — bez niej zestaw pokazywalby stan 0."""
    sql = available_stock_sql("t")
    assert "OUTER APPLY" in sql.upper()
    assert "tw_Komplet" in sql
    assert "tw_Rodzaj = 8" in sql


def test_dzielenie_przez_zero_jest_zabezpieczone():
    """Komplet ze skladnikiem o ilosci 0 nie moze wywrocic zapytania."""
    assert "NULLIF(k.kpl_Liczba, 0)" in available_stock_sql("t")


def test_alias_i_magazyn_trafiaja_do_zapytania():
    sql = available_stock_sql("pi", mag_id=3)
    assert "pi.tw_Id" in sql
    assert "st_MagId = 3" in sql
    # mag_id przechodzi przez int() — do SQL nie ma jak trafic nic innego niz liczba.
    assert "st_MagId = 3" in available_stock_sql("pi", mag_id="3")
