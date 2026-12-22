# Formula cheatsheet · Corporate Finance (sample)

> 6 formulas · generated from formulas.json · sources in brackets

## C01

| ID | Name & Formula | Variables & Use |
|---|---|---|
| `F-C01-01` | **Net present value (NPV)** · $NPV = \sum_{t=0}^{n} \frac{CF_t}{(1+k)^t}$ | $CF_t$=cash flow in year t; $k$=cost of capital; $n$=length of the project; *To accept or reject a project, and to choose between mutually exclusive ones.* |
| `F-C01-02` | **Internal rate of return (IRR)** · $\sum_{t=0}^{n} \frac{CF_t}{(1+IRR)^t} = 0$ | $IRR$=rate at which NPV is zero; $CF_t$=cash flow in year t; *To compare a project's return with the cost of capital.* |
| `F-C01-03` | **Interpolating the IRR** · $IRR \approx k_1 + (k_2 - k_1)\frac{NPV_1}{NPV_1 - NPV_2}$ | $k_1$=rate with a positive NPV; $k_2$=rate with a negative NPV; *To estimate the IRR without a financial calculator.* |

## C02

| ID | Name & Formula | Variables & Use |
|---|---|---|
| `F-C02-01` | **Cost of equity (CAPM)** · $r_e = r_f + \beta (r_m - r_f)$ | $r_f$=risk-free rate; $\beta$=market risk of the share; *To estimate what shareholders ask for.* |
| `F-C02-02` | **Weighted average cost of capital** · $WACC = \frac{E}{V} r_e + \frac{D}{V} r_d (1 - T)$ | $E$=market value of equity; $D$=market value of debt; $T$=tax rate; *To discount projects as risky as the company itself.* |

## C03

| ID | Name & Formula | Variables & Use |
|---|---|---|
| `F-C03-01` | **Bond price** · $P = \sum_{t=1}^{n} \frac{C}{(1+y)^t} + \frac{F}{(1+y)^n}$ | $C$=yearly coupon; $F$=face value; $y$=market yield; *To price a bond with fixed coupons.* |
