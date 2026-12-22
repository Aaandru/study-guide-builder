# C01 · Criterii de evaluare a proiectelor: VAN și RIR

> Sursa: sample (conținut demonstrativ, nu dintr-un curs real) · Exersat în: S01

## Întrebări de pornire

Încearcă să răspunzi înainte de a citi, chiar dacă ghicești.

1. Ai prefera 1.000 de lei azi sau 1.000 de lei peste un an? De ce?
2. Un proiect cere 1.000 de lei și aduce în total 1.200 de lei. Este sigur profitabil?

> [!success]- Răspunsuri (verifică după citire)
> 1. Azi: banii pot fi investiți la costul capitalului $k$ (vezi Actualizarea fluxurilor).
> 2. Nu neapărat: contează când vin banii și cât este $k$ (vezi S01, Exercițiul 1).

## Ce trebuie să știi

- Valoarea actualizată netă (NPV) măsoară cu cât crește averea acționarilor dacă proiectul se realizează.
- Un proiect cu VAN > 0 se acceptă; între proiecte mutual exclusive se alege VAN-ul cel mai mare.
- Rata internă de rentabilitate (IRR) este rata de actualizare la care VAN = 0.
- RIR > k înseamnă acceptare, dar RIR poate clasa greșit proiectele mutual exclusive.

## Teorie

### Actualizarea fluxurilor de numerar

Un leu primit peste un an valorează mai puțin decât un leu azi, deoarece banii de azi pot fi investiți la costul capitalului $k$. Actualizarea aduce toate fluxurile la momentul 0, unde pot fi adunate.

### Valoarea actualizată netă

Valoarea actualizată netă (NPV) se obține prin actualizarea fiecărui flux și însumarea rezultatelor (F-C01-01). Investiția inițială $CF_0$ este negativă și nu se actualizează.

### Rata internă de rentabilitate

Rata internă de rentabilitate (IRR) este soluția ecuației F-C01-02. Nu are formulă explicită: se găsește prin încercări sau prin interpolare liniară (F-C01-03).

| Criteriu | Regula de decizie | Limită principală |
|---|---|---|
| VAN | Acceptă dacă VAN > 0 | Depinde de alegerea lui $k$ |
| RIR | Acceptă dacă RIR > k | Poate clasa greșit proiectele de mărimi diferite |

## Formule

| ID | Formula | Pe scurt |
|---|---|---|
| F-C01-01 | $VAN = \sum_{t=0}^{n} \frac{CF_t}{(1+k)^t}$ | Suma fluxurilor actualizate |
| F-C01-02 | $\sum_{t=0}^{n} \frac{CF_t}{(1+RIR)^t} = 0$ | Rata la care VAN = 0 |
| F-C01-03 | $RIR \approx k_1 + (k_2 - k_1)\frac{VAN_1}{VAN_1 - VAN_2}$ | Interpolare liniară |

## Exemplu rezolvat din curs

**Date:** $I_0 = 1000$ lei; $CF_{1-3} = 400$ lei; $k = 8\%$
**Se cere:** VAN; se acceptă proiectul?
**Metoda:** F-C01-01

$$VAN = -1000 + \frac{400}{1.08} + \frac{400}{1.08^2} + \frac{400}{1.08^3}$$

$$VAN = -1000 + 370.37 + 342.94 + 317.53 = 30.84$$

**Răspuns:** VAN = 30,84 lei > 0, deci proiectul se acceptă.
**Verificare:** cu factorul de anuitate, $400 \times 2.5771 = 1030.84$, iar $1030.84 - 1000 = 30.84$.

> [!question]- Explică-ți singur: de ce nu se actualizează cei 1.000 de lei?
> Sunt plătiți la momentul 0, iar factorul de actualizare este $(1.08)^0 = 1$.

> [!warning] Greșeală frecventă
> Actualizarea investiției din anul 0. Ea este deja exprimată în valoare prezentă.

## Exerciții propuse

**E1** (ușor) Calculați VAN pentru fluxurile −800, 300, 300, 300, la $k = 10\%$.

> [!tip]- Indiciu
> Factorul de anuitate pe 3 ani la 10% este 2,4869.

> [!success]- Răspuns
> VAN = −53,94 lei, deci proiectul se respinge.

**E2** (mediu) Pentru același proiect, RIR este mai mare sau mai mică decât 10%? Justificați fără calcule.

> [!success]- Răspuns
> Mai mică: VAN la 10% este negativ, iar VAN scade când rata crește, deci VAN = 0 la o rată sub 10% (RIR ≈ 6,13%).

## Întrebări Feynman

- „De ce actualizăm fluxurile? 400 de lei nu sunt tot 400 de lei?”
- „Dacă RIR e 9,7% și costul capitalului 8%, de ce mai calculăm VAN?”

## Autoevaluare

**Descărcare din memorie:** închide ghidul și scrie în 2 minute tot ce reții (ideile-cheie și formulele), apoi compară.

1. Ce semn are VAN când RIR < k?
2. De ce nu se actualizează $CF_0$?
3. Calculați VAN pentru −100, 110 la $k = 10\%$.

> [!success]- Răspunsuri
> 1. Negativ.
> 2. Are loc la momentul 0, deci factorul de actualizare este 1.
> 3. VAN = −100 + 110/1,1 = 0.
