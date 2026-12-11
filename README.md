# VHDL Lab

VHDL Lab je desktop aplikacija za pisanje, proveru i simulaciju VHDL-2008 koda. Rezultati, poruke GHDL-a i vremenski dijagram signala prikazuju se u istom prozoru.

![VHDL Lab](docs/screenshot.png)

## Pokretanje na Windowsu

1. Instaliraj [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Preuzmi i raspakuj [GHDL za Windows x64](https://github.com/ghdl/ghdl/releases/tag/v6.1.0). Na stranici izdanja izaberi `ghdl-mcode-6.1.0-ucrt64.zip`.
3. Otvori PowerShell u direktorijumu repozitorijuma i pokreni aplikaciju.

   ```powershell
   uv run app.py
   ```

   uv sam instalira Python i PySide6 (Qt). Bez uv-a: `pip install pyside6`, pa `python app.py` (Python 3.10+).

4. Ako `ghdl` nije na `PATH`, klikni **GHDL** i izaberi `bin\ghdl.exe` iz raspakovanog direktorijuma. Putanju za svako pokretanje možeš zadati i promenljivom `GHDL`.

## Rad u aplikaciji

- U **Dizajn** unesi opis kola, a u **Testbench** kod koji zadaje pobude i proverava izlaze. Dugmad **Otvori** i **Sačuvaj** rade nad aktivnim tabom. Fajlovi su u UTF-8 formatu.
- Pritisni **F5** (ili **Ctrl+Enter**). Ako testbench ima tačno jedan entitet, naziv se prepoznaje automatski. U polje **Do vremena** upiši granicu simulacije, npr. `100ns`.
- Klikni na poruku u tabu **Rezultati** da skočiš na liniju u editoru. Česte greške imaju kratko objašnjenje na srpskom. Originalne poruke su u tabu **GHDL izlaz**.
- U tabu **Signali** izaberi signale i klikni na dijagram da očitaš vrednosti u određenom trenutku. Dugmad **+** i **−** ili **Ctrl + točkić** menjaju uvećanje, **Shift + točkić** pomera vreme, a **⤢** vraća ceo prikaz. Magistrale se prikazuju heksadecimalno. Prikaz obuhvata signale koje GHDL izvozi u VCD i do 16 izabranih signala odjednom.

![Signali](docs/signals.png)

## Provere u testbenchu

Za proveru koristi `assert` sa porukom i `severity error` ili `severity failure`. Aplikacija prikazuje vreme i tekst prve takve neuspele provere, a GHDL zaustavlja simulaciju. Ako želiš da vidiš i pojedinačne prolaze, posle uspešne provere ispiši `report` sa `severity note` i prefiksom `PASS:`. VHDL ne ispisuje uspešan `assert`, pa broj prolaza prati poruke koje je testbench prijavio.

## Licenca

[MIT](LICENSE) · Aleksa Djorovic
