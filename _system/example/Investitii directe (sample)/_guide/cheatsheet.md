# Fișă de formule · Investitii directe (sample)

> 3 formulas · generated from formulas.json · sources in brackets

## C01

| ID | Name & Formula | Variables & Use |
|---|---|---|
| `F-C01-01` | **Valoarea actualizată netă (NPV)** · $VAN = \sum_{t=0}^{n} \frac{CF_t}{(1+k)^t}$ | $CF_t$=fluxul de numerar din anul t; $k$=costul capitalului; $n$=durata proiectului; *Decizia de acceptare a unui proiect și alegerea între proiecte mutual exclusive.* |
| `F-C01-02` | **Rata internă de rentabilitate (IRR)** · $\sum_{t=0}^{n} \frac{CF_t}{(1+RIR)^t} = 0$ | $RIR$=rata la care VAN devine zero; $CF_t$=fluxul de numerar din anul t; *Compararea randamentului proiectului cu costul capitalului.* |
| `F-C01-03` | **Interpolarea liniară a RIR** · $RIR \approx k_1 + (k_2 - k_1)\frac{VAN_1}{VAN_1 - VAN_2}$ | $k_1$=rata la care VAN este pozitiv; $k_2$=rata la care VAN este negativ; $VAN_1$=VAN la rata $k_1$; $VAN_2$=VAN la rata $k_2$; *Estimarea RIR fără calculator financiar, între două rate apropiate.* |
