# Finance review pack

**30 December 2026 · Rule version 6 · For the two finance reviewers**

This prepares the sign-off in sections C2 and C3 of the [finance reference](due_diligence_agent_finance_reference_1.md). An AI assistant wrote it. **It isn't a review by a qualified person, and nothing here is signed.** The numbers behind it are in the [test log](test_log.md).

## Can the rules be used for real decisions?

**No.** Three things are missing, and only the first can be done by testing:

| What is missing | Where it stands | Who |
|---|---|---|
| **Two clean test rounds in a row** | Zero after four rounds | Tests, after the ten decisions below |
| **Two reviewers' signatures** | Prepared here, not signed | Reviewer 1 to be confirmed. Reviewer 2: Dixon |
| **The Listing Rules check** | Not started | A person, by hand. HKEX's terms don't allow automated access |

**Reviewer 1:** Hans approved most of the rules, so someone else would be more independent.

**Order of work:** decide the ten fixes, write version 7, rerun the earlier cases, then run rounds 5 and 6. Sign only if both are clean. If one isn't, the count starts again. Signing first means signing rules that will change.

## 1. Ten decisions from the tests

Decide **68 and 72 first**. They give wrong answers today, and the code depends on them.

| # | Proposed fix | Recommendation | What it changes | Your decision |
|---|---|---|---|---|
| **68** | A loss gets 20% bigger in the Downside case, 35% in the Severe case | **Approve.** The current rule makes a loss smaller, which is wrong arithmetic | No decision so far | |
| **69** | Run T3, L5 and L17 with and without the owner's loan. If the core test passes only without it, the best decision is Lend with conditions, and the condition is a signed agreement ranking the owner's loan behind ours before any money goes out. If the owner won't sign, it counts in full | **Approve.** Banks use such agreements | Advance JV: No lend to Lend with conditions | |
| **70** | N3 leaves out one-off gains, like K6 | **Approve.** The two are meant to be the same test | None known. Insurers weren't rerun | |
| **71** | A negative yearly return since launch, after three years or more, fails the core test | **Approve.** The three years are our own choice | None. Both funds tested have good returns | |
| **72a** | T3 counts interest only on trade and gold loans, up to the value of the stock and unpaid invoices behind them. **Only if L16 is 1.00x or more** | **Approve, with a cap to discuss.** Stock can fall in value, so consider counting only part of it. Without the L16 condition, Top Win, a loss-making trader, would also pass | JM Group: No lend to Lend with conditions. Leaving out its released provisions, it passes only by using cash it already holds | |
| **72b** | T3 leaves out other lenders' repayments if L16 is 1.50x or more in the Downside case and L8 is Healthy | **Approve.** It uses levels already in the file. The five weak borrowers that could be tested all fail it: Country Garden, Cathay in 2020, New World, Emperor and Shui On. Road King, which defaulted later, couldn't be tested | Swire: no longer limited to 2 years. Chow Tai Fook passes without its bond sale | |
| **73** | K9's Warning counts towards three Warnings | **Approve** | PacWest and Western Alliance: Lend to Lend with conditions | |
| **74** | Show sales to companies under the same owner. Above half is High | **Approve the disclosure. Test the level first:** it comes from one company | None: GreenVector already has conditions | |
| **75** | Ask any unlisted company run by its owner for a guarantee | **Approve** | Advance JV gets one more condition | |
| **76** | Use the 8% floor in fair price-to-book | **Approve.** It matches the DCF recipe | BOC Hong Kong: value HK$62 to HK$47, still Hold | |
| **77** | A fall in the latest quarter's sales is a Warning for a start-up | **Approve as a Warning only.** One company, and one quarter can mislead | None by itself | |

**Two older questions**

| # | Question | Recommendation | Your decision |
|---|---|---|---|
| **56** | Which beta to use at a public offer | Industry average from Damodaran's January table, adjusted for the company's own debt, with the 8% floor | |
| **59** | A new company set up by a strong group | Test the parent instead, if it signs a full guarantee. Otherwise still No lend | |

## 2. Version 6, still to be confirmed by Hans

Dixon approved the five fixes. These details were chosen while writing them, and nobody has approved them yet.

| Detail | Recommendation | Evidence | Your decision |
|---|---|---|---|
| L18 sits in the Working capital family | **Approve** | It measures the same weakness as L12 | |
| L5 also uses the agreed schedule | **Approve** | Otherwise L5 and L17 would count different debt | |
| The full loan counts after a missed payment, or with no schedule | **Approve, together with 69** | Masonglory and Advance JV | |
| One year of cash flow can't make L18 High | **Approve** | The High level needs two years | |
| One-off losses stay in K6 and K7 | **Approve** | Cautious: HSBC would look better without them | |
| Banks that report every six months use the latest half-year | **Approve** | Hong Kong banks: Dah Sing, Bank of East Asia, Chong Hing, Nanyang | |

## 3. Recommendations for section C2

| Group | IDs | Recommendation | Evidence and weak points |
|---|---|---|---|
| **Benchmark found** | L1 to L5, L8 to L10, L13 to L15, L17 | **Approve L1 to L5, L8, L9, L13 and L17. Approve L10, L14 and L15 as levels only** | Used on more than 20 borrowers. L5, L8 and L9 come from rules for mainland developers, so they are strict for companies with little equity: HKT reaches 105% and Samsonite 104%. **L10, L14 and L15 have no real test** |
| **Benchmark found** | E1, E6, S1 to S3 | **Approve** | S3 has no test with real customer data |
| **Benchmark found** | C2, B1, B2, B5, F3, F5, A1, A3 | **Approve** | B1 uses long-run default rates, not today's. F5's level comes from US funds |
| **Benchmark found** | K1 to K3, K5, N1, N2 | **Approve** | N1 fits Hong Kong's scale. A foreign insurer must be read on its own: Manulife's 136% is well above Canada's 100% target |
| **From the arithmetic** | L16, E4, E5, E9, B1, K6, K7 (loss for the year), N3, M4, A5 | **Approve** | Together, L16 and L17 rejected the clearly failing borrowers: Country Garden, New World, Emperor and Green Circle. **They don't separate the middle.** In round 4, Shui On, Swire, JM Group and Chow Tai Fook all failed L17 only. T3 decided between them, and T3 has known faults (72) |
| **No benchmark** | L18, K7 (quarterly loss) | **Approve, and keep testing** | L18 flagged Masonglory and Advance JV. The K7 test fires on two banks: New York Community Bancorp, which it was written for, and Credit Suisse, which was already High. Eight others pass. Hang Seng and Silicon Valley Bank weren't checked |
| **No benchmark** | K7 (deposit levels) | **Approve** | Western Alliance lost 11% in the quarter its shares fell 65%. Credit Suisse also lost deposits fast |
| **No benchmark** | L6, L7, L11, L12, trend flag | **Keep capped at Warning** | L6 and L7 fire often and rarely matter alone. **L12 has no recorded test,** and the trend flag is barely tested |
| **No benchmark** | K4, K8, K9, S7, S8, F1, F4, F6, G1, A2 | **Approve. Change K9 as in 73** | Each flagged at least one real case, but S7 and S8 rest on one company each |
| **No benchmark** | E2, E3, E7, E8, S4 to S6 | **Keep capped at Warning** | No evidence strong enough for High. E8 has never been found in a public document |
| **No benchmark** | C1, C3, B4, F2, G2, A4, REIT 40% line | **Keep capped at Warning** | Only useful as flags |
| **Our own rules** | A2.2 to A2.6 | **Approve, with 73** | The families and the decision table gave one answer in all 112 tests |
| **Our own rules** | A3.4, A3.5 | **Approve A3.4. Change A3.5 as in 68** | Recheck A3.4 after 15 January 2027 |
| **Our own rules** | A3.10, A3.11 | **Change first: 69, 72 and 75.** Then approve | T3 is the weakest rule in the file. The SME line of HK$500 million is now confirmed in law |
| **Our own rules** | A4.7 recipe | **Approve for Hold and Sell. Not proven for Buy** | 15 shares, or 16 with ZhongAn, and no Buy yet. Five Holds were clearly too cautious: Pop Mart (+433% in a year), Crystal (+93%), Tencent (+80%), Stella (+47%) and BOC Hong Kong (+36%). BOC Hong Kong used price-to-book, not this recipe |
| **Our own rules** | A5.4 | **Approve, with 56 and 77** | Every public offer ends at conditions or worse until a beta rule exists |

**How far these recommendations go.** They rest on public documents, mostly for companies whose later history is known. A good result can also be luck. They don't replace your own judgement.

## 4. Section C3: the Listing Rules, by hand

1. Open the HKEX Listing Rules in your own browser.
2. Look up each rule in the C3 table and compare it with section A11: the number, the limit, the deadline and the exceptions.
3. **Start with these three,** which are marked "check first": 13.24, 13.24A and 13.50A.
4. Then the public float rules, because they changed on 1 January 2026.
5. Leave Chapters 14 and 14A for last. HKEX may change them soon.
6. Write your name and the date in the table. If something is wrong, note the correct text and don't change A11 until both reviewers have seen it.

## 5. Quick checks only a person can do

| Task | Why |
|---|---|
| Open Crystal International's 2023 annual report. Read the audit opinion and look for pledged shares | It could be the first Buy. Its site links the report to a mirror that automated tools may not use |
| Find Asia Financial's solvency ratio (N1) and combined ratio (N2) for 2024 | Its site shows an anti-robot check |
| Find dated prices for HKT's 3.25% 2029 bond and Shui On's 5.5% 2026 bond | B1 and B5 couldn't be tested |

## 6. Dates to remember

| Date | What to recheck |
|---|---|
| **11 January 2027** | HKMA's CR-G-2 consultation closes. Recheck A3.7 when the final text is out |
| **15 January 2027** | S&P's comment period closes. Recheck L3, L4, L13, L14 and A3.4 |
| **Not announced** | HKEX's conclusions on Chapters 14 and 14A |

## 7. Sign-off

Sign only after version 7 has passed two clean rounds.

| | Reviewer 1 | Reviewer 2 |
|---|---|---|
| **Name** | | |
| **Qualification** | | |
| **Rule version signed** | | |
| **Date** | | |
| **Groups not approved, and why** | | |
