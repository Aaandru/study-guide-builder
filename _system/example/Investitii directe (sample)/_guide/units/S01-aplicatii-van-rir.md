# S01 · Aplicații VAN și RIR

> Sursa: sample (conținut demonstrativ) · Teoria în: C01

## Recapitulare rapidă

Formule folosite: F-C01-01, F-C01-02, F-C01-03. Toate fluxurile se aduc la momentul 0 cu același $k$.

## Exerciții rezolvate

### Exercițiul 1

**Enunț:** Proiectul B presupune o investiție de 1.000 lei și generează 100, 300 și 800 lei în anii 1-3. Costul capitalului este 8%. Calculați VAN și decideți.
**Date:** $CF_0 = -1000$; $CF_1 = 100$; $CF_2 = 300$; $CF_3 = 800$; $k = 8\%$
**Se cere:** VAN, decizia
**Metoda:** F-C01-01, deoarece fluxurile sunt neuniforme și nu se poate folosi factorul de anuitate.

$$VAN = -1000 + \frac{100}{1.08} + \frac{300}{1.08^2} + \frac{800}{1.08^3}$$

$$VAN = -1000 + 92.59 + 257.20 + 635.07 = -15.14$$

**Răspuns:** **VAN = −15,14 lei < 0, deci proiectul se respinge.** Fluxurile mari vin târziu și sunt actualizate puternic.
**Verificare:** suma neactualizată este 1.200 lei > 1.000 lei, dar actualizarea ia mai mult de 200 lei, ceea ce este plauzibil cu fluxul mare în anul 3.

> [!question]- Explică-ți singur: de ce nu folosim aici factorul de anuitate?
> Fluxurile sunt diferite de la an la an, iar factorul de anuitate presupune fluxuri egale.

> [!warning] Greșeală frecventă
> „Suma fluxurilor e mai mare decât investiția, deci proiectul e bun.” Fără actualizare, comparația nu are sens.

### Exercițiul 2

**Enunț:** Estimați RIR pentru proiectul B prin interpolare între 6% și 8%.
**Date:** $VAN(6\%) = 33.03$; $VAN(8\%) = -15.14$
**Se cere:** RIR aproximativ
**Metoda:** F-C01-03

$$RIR \approx 6\% + (8\% - 6\%) \cdot \frac{33.03}{33.03 - (-15.14)} = 6\% + 2\% \cdot 0.686 = 7.37\%$$

**Răspuns:** **RIR ≈ 7,37%** (valoarea exactă este 7,36%). Deoarece RIR < 8%, proiectul se respinge, la fel ca după VAN.
**Verificare:** interpolarea liniară supraestimează ușor RIR, deoarece curba VAN este convexă și coarda trece deasupra ei.

## Variante de exersat

**V1** (completare) Proiectul E: −1.500, 500, 600, 700 lei; $k = 9\%$. Primii pași sunt făcuți, termină tu:
$VA_1 = 500/1.09 = 458.72$; $VA_2 = 600/1.09^2 = 505.01$; $VA_3 = \ ?$; $VAN = \ ?$

> [!success]- Răspuns
> $VA_3 = 700/1.09^3 = 540.53$; VAN = −1.500 + 458,72 + 505,01 + 540,53 = 4,25 lei > 0, deci se acceptă, la limită (RIR ≈ 9,15%).

**V2** Proiectul C: −2.000, 600, 700, 800, 500. Calculați VAN la 8% și la 10%.

> [!success]- Răspuns
> VAN(8%) = 158,27 lei; VAN(10%) = 66,53 lei. Ambele sunt pozitive, deci RIR > 10% (exact: 11,54%).

## Autoevaluare

1. De ce interpolarea dă doar o aproximare a RIR?

> [!success]- Răspuns
> 1. Relația VAN–rată nu este liniară, ci convexă.
