# ADR 005: Szablony importu i dywizje z wklejonych wyników

- Status: accepted
- Data: 2026-12-25
- Powiązane: [division_import.py](../../division_import.py), [database.py](../../database.py)
  (`import_templates`, `template_divisions`, `division_aliases`)
- Uzupełnia: [ADR 002](002-division-mapping.md)

## Kontekst

Plik `.cab` zawiera tylko numer dywizji (`DivId`). Numery 10–13 to dywizje strzelbowe, ale
w zawodach pistoletowych, PCC i mini rifle numery bywają inne, a `DivId 1` to w zależności
od zawodów Open albo Mini Rifle. Żadne pole w pliku tego nie rozróżnia. Administrator musiał
poprawiać dywizje ręcznie, a mapowanie z ADR 002 nie umie rozdzielić jednej dywizji na dwie.

## Decyzja

1. **Szablon** tłumaczy `DivId` na dywizję. Na starcie są dwa: „Strzelba” (domyślny)
   i „Pistolet / PCC / Mini Rifle”.
2. **Wklejone wyniki** (cała strona z tabelą) przypisują dywizję każdemu zawodnikowi.
   Dopasowanie: imię i nazwisko bez znaków diakrytycznych i kolejności, imienników
   i różnice pisowni rozstrzyga łączny czas.
3. Pierwszeństwo: wyniki → wybór w podglądzie → szablon → nazwa z parsera.
4. Dywizje są **zapisywane w danych zawodów** przy imporcie (nazwa z parsera zostaje
   w `parser_division`), a punkty przeliczane w dywizjach o zmienionym składzie. Edycja
   szablonu nie zmienia więc wcześniej zapisanych zawodów.
5. Ostrzeżenia (inny rodzaj broni, brak `DivId` w szablonie) **nie blokują** importu.
6. Zastosowanie szablonu lub wyników do zapisanych zawodów usuwa ich ręczne mapowania
   dywizji (kolory zostają), bo odnosiły się do poprzednich nazw.
7. Nazwy: „PC Optic” to „PCC Optics”. Warianty Mini Rifle są łączone w „Mini Rifle” tylko,
   gdy w meczu występuje jeden z nich. Inny wybór z podglądu jest zapamiętywany.

Wklejony tekst nie jest przechowywany.

## Konsekwencje

- Parser tekstu zależy od układu strony z wynikami (nagłówek z `Name` i `Div`, tabulatory).
  Gdy się zmieni, zostają szablony i mapowanie ręczne.
- Zawody zaimportowane wcześniej nie zmieniają się same.
