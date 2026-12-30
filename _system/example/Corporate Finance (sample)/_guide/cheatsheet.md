# Formula cheatsheet · Corporate Finance (sample)

> 6 formulas · generated from formulas.json · sources in brackets

## C01

| Name & Formula | Variables & Use |
|---|---|
| **Net present value (NPV)**<br>$NPV = \sum_{t=0}^{{\textcolor{#7e22ce}{n}}} \frac{{\textcolor{#1d4ed8}{CF_t}}}{(1+{\textcolor{#c2410c}{k}})^t}$ | $\textcolor{#1d4ed8}{CF_t}$=cash flow in year t; $\textcolor{#c2410c}{k}$=cost of capital; $\textcolor{#7e22ce}{n}$=length of the project; *To accept or reject a project, and to choose between mutually exclusive ones.* |
| **Internal rate of return (IRR)**<br>$\sum_{t=0}^{n} \frac{{\textcolor{#c2410c}{CF_t}}}{(1+{\textcolor{#1d4ed8}{IRR}})^t} = 0$ | $\textcolor{#1d4ed8}{IRR}$=rate at which NPV is zero; $\textcolor{#c2410c}{CF_t}$=cash flow in year t; *To compare a project's return with the cost of capital.* |
| **Interpolating the IRR**<br>$IRR \approx {\textcolor{#1d4ed8}{k_1}} + ({\textcolor{#c2410c}{k_2}} - {\textcolor{#1d4ed8}{k_1}})\frac{NPV_1}{NPV_1 - NPV_2}$ | $\textcolor{#1d4ed8}{k_1}$=rate with a positive NPV; $\textcolor{#c2410c}{k_2}$=rate with a negative NPV; *To estimate the IRR without a financial calculator.* |

## C02

| Name & Formula | Variables & Use |
|---|---|
| **Cost of equity (CAPM)**<br>$r_e = {\textcolor{#1d4ed8}{r_f}} + {\textcolor{#c2410c}{\beta}} (r_m - {\textcolor{#1d4ed8}{r_f}})$ | $\textcolor{#1d4ed8}{r_f}$=risk-free rate; $\textcolor{#c2410c}{\beta}$=market risk of the share; *To estimate what shareholders ask for.* |
| **Weighted average cost of capital**<br>$WACC = \frac{{\textcolor{#1d4ed8}{E}}}{V} r_e + \frac{{\textcolor{#c2410c}{D}}}{V} r_d (1 - {\textcolor{#7e22ce}{T}})$ | $\textcolor{#1d4ed8}{E}$=market value of equity; $\textcolor{#c2410c}{D}$=market value of debt; $\textcolor{#7e22ce}{T}$=tax rate; *To discount projects as risky as the company itself.* |

## C03

| Name & Formula | Variables & Use |
|---|---|
| **Bond price**<br>$P = \sum_{t=1}^{n} \frac{{\textcolor{#1d4ed8}{C}}}{(1+{\textcolor{#7e22ce}{y}})^t} + \frac{{\textcolor{#c2410c}{F}}}{(1+{\textcolor{#7e22ce}{y}})^n}$ | $\textcolor{#1d4ed8}{C}$=yearly coupon; $\textcolor{#c2410c}{F}$=face value; $\textcolor{#7e22ce}{y}$=market yield; *To price a bond with fixed coupons.* |
