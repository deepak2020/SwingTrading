# Intraday Momentum and Time-of-Day Return Patterns in Equities: Evidence and Survival Net of Retail Costs

> **How these notes were made:** WebFetch could not reach any primary PDF host in this session. ssrn/nd.edu/arxiv/diva-portal/monash/nottingham/unisg/mql5 all failed with DNS "ENOTFOUND", so the session's network allowlist blocks them. Every number below comes from web-search result extracts of the primary papers, their abstracts or repository pages, or from named secondary summaries. Before anyone relies on a number for a trading decision, check it against the PDF; the URLs are given. Where only a secondary source supports a number, the note says so.

## 1. Rules and headline results (returns, Sharpe, hit rate), markets and periods

### Takeaway
The main paper is Gao, Han, Li & Zhou (JFE 2018). In SPY, the "first half-hour" return, measured from the **previous close** to 10:00 ET, predicts the last half-hour return. R² is about 1.6%. A long/short timing rule earned 6.67% a year gross with a Sharpe of 1.08 over 1993–2013. Baltussen, Da, Lammers & Martens (JFE 2021) extend this to more than 60 futures over 1974–2020 and use the rest-of-day return as the signal. They report asset-class Sharpe ratios of 0.87–1.73 and attribute the effect to gamma hedging. The overnight/intraday split (Lou-Polk-Skouras 2019; Berkman et al. 2012; Boyarchenko-Larsen-Whelan 2023) and end-of-day reversal (Baltussen-Da-Soebhag 2024/25) are separate, well-documented patterns. Their edges are only a few basis points per day.

### Cited Findings
**(a) Market intraday momentum (time-series)**
- Gao, Han, Li & Zhou, "Market intraday momentum," *JFE* 129(2), 394–414 (2018). Data: high-frequency SPY, 1993–2013. The first half-hour return, measured from the previous day's close, predicts the last half-hour return. In-sample R² is about 1.6%. Adding the 12th (second-to-last) half-hour return raises R² to 2.6%. — [EconPapers record](https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414); [WUSTL profile](https://profiles.wustl.edu/en/publications/market-intraday-momentum/)
- The same paper finds intraday momentum in 10 other actively traded domestic and international ETFs. Predictability rises with volatility and volume. It is stronger on high-volatility days, recession days and some macro-news-release days. — [EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414); [Alpha Architect summary](https://alphaarchitect.com/attention-prop-traders-the-first-half-hour-of-trading-predicts-the-last-half-hour/)
- The working-paper version (SSRN 2440866, 2014) used Jan 4, 1999 – Dec 31, 2012. The published JFE sample is 1993–2013. — [SSRN WP copy](https://www.smallake.kr/wp-content/uploads/2015/01/SSRN-id2440866.pdf); [Alpha Architect](https://alphaarchitect.com/2014/08/attention-prop-traders-the-first-half-hour-of-trading-predicts-the-last-half-hour/)
- Timing rule: go long SPY over the last half-hour if the first-half-hour return is positive and short if it is negative. It earned an average **6.67%/yr** with SD 6.19% and **Sharpe 1.08**. Daily buy-and-hold had a Sharpe of 0.29. These figures are gross. — [Japan Market Notes summary](https://japanmarketnotes.com/research/irl-0650/); [GitHub review of paper](https://github.com/8W9aG/open-familyoffice/pull/647) (secondary sources; agree with each other)
- Mechanism proposed by Gao et al.: informed traders and those rebalancing (e.g., late-informed investors) concentrate their trading at the open and the close. — [EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414)
- Baltussen, Da, Lammers & Martens, "Hedging demand and market intraday momentum," *JFE* 142(1), 377–403 (2021). Data: intraday returns on **60+ futures** (equities, bonds, commodities, FX), 1974–2020. The signal is the **rest-of-day return** (open to ~30 min before close). It positively predicts the last 30 minutes, and the move **reverts over the following days**. The paper links this to gamma hedging by options market makers and leveraged ETFs. — [EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:142:y:2021:i:1:p:377-403); [Erasmus repository](https://repub.eur.nl/pub/131621)
- Baltussen et al. report "high and attractive (annualized) Sharpe ratios between 0.87 and 1.73 at the asset-class level." For equity index futures, a secondary summary gives **6.86% annualized, 3.96% vol, Sharpe 1.73**. Buy-and-hold had vol 17.29% and Sharpe 0.51. — [ResearchGate abstract](https://www.researchgate.net/publication/351315710_Hedging_demand_and_market_intraday_momentum); [GitHub review (secondary)](https://github.com/8W9aG/open-familyoffice/issues/1070)
- Zarattini, Aziz & Barbon, "Beat the Market: An Effective Intraday Momentum Strategy for S&P500 ETF (SPY)" (SFI WP 24-97, May 2024; revised Feb 2025).
  - Rules: a "Noise Area" band around the open, built from the average intraday move to that minute over the last 14 days. Enter in the breakout direction (checked at :00/:30). Exit with a VWAP trailing stop, with volatility-targeted sizing.
  - Results 2007 – early 2024: **1,985% total return net of costs, 19.6%/yr, Sharpe 1.33**. Max drawdown is about −25% (secondary).
  - The paper placed 4th in the Quantpedia Awards 2025.
  — [SFI page](https://www.sfi.ch/de/publications/n-24-97-beat-the-market-an-effective-intraday-momentum-strategy-for-s-p500-etf-spy); [IDEAS](https://ideas.repec.org/p/chf/rpseri/rp2497.html); [CXO Advisory summary](https://www.cxoadvisory.com/momentum-investing/complex-intraday-time-series-momentum-strategy-applied-to-spy/); [UniSG news](https://fsi.unisg.ch/de/newsdetail/news/quantpedia-awards-2025-fsis-barbon-and-team-secure-4th-place-with-intraday-momentum-strategy/)
- At the stock level, Zeming Li finds that the first half-hour return and first half-hour volatility predict the last half-hour return in the cross-section. In China, a "last hour momentum" appears: the 6th (7th) half-hour predicts the next half-hour. — (search-result summary of follow-up literature; [SJTU PDF](https://www.acem.sjtu.edu.cn/ueditor/jsp/upload/file/20230705/1688558855821058862.pdf), not verified in full text)

**(b) Overnight vs intraday decomposition**
- Lou, Polk & Skouras, "A tug of war: Overnight versus intraday expected returns," *JFE* 134(1), 192–213 (2019).
  - Across 14 strategies, profits are earned either entirely overnight (momentum and several others) or entirely intraday (e.g., reversal, many other anomalies), usually with opposite signs across the two periods.
  - The overnight clientele is linked to individuals and the intraday clientele to institutions.
  — [LSE PDF](https://personal.lse.ac.uk/polk/research/TugOfWar.pdf); [EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:134:y:2019:i:1:p:192-213)
- Lou-Polk-Skouras numbers, from search extracts of the working versions:
  - Momentum's overnight-minus-intraday spread is about **2%/month**, and the intraday momentum component is insignificant.
  - A hedge sorted on past one-month overnight returns earns **3.47%/month overnight**, followed by an intraday reversal.
  - The reversal-type strategy has an intraday return of **−3.24%/month**.
  — [NBER 2015 version](https://conference.nber.org/confer/2015/APf15/Lou_Polk_Skouras.pdf); [LSE Research Online](https://researchonline.lse.ac.uk/id/eprint/87481/7/Polk_Tug%20of%20War.pdf)
  - **Conflict:** one extract says value-weighted close-to-close momentum (1.28%/mo) splits into 0.96% intraday and 0.23% overnight. That contradicts the headline. I could not verify which version or specification it comes from; check the PDF.
- Kelly & Clark (2011), "Returns in trading versus non-trading hours: The difference is day and night," *Journal of Asset Management* 12(2):132–145. Risk-adjusted returns from holding stocks outside trading hours differ from (exceed) those during trading hours, which contradicts market efficiency. — [IDEAS](https://ideas.repec.org/a/pal/assmgt/v12y2011i2d10.1057_jam.2011.2.html)
- Berkman, Koch, Tuttle & Zhang (2012), "Paying attention: Overnight returns and the hidden cost of buying at the open," *JFQA* 47:715–741. Data: 13 years of US intraday data. Attention-driven retail buying at the open pushes high-attention stocks up overnight, and the move reverses during the trading day. Buying at the open is therefore a "hidden cost." — [Cambridge PDF](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/F9AAD159B512C651F09D5D52011D88E0/S0022109012000270a.pdf/paying-attention-overnight-returns-and-the-hidden-cost-of-buying-at-the-open.pdf); [BearWorks](https://bearworks.missouristate.edu/articles-cob/576/)
- Boyarchenko, Larsen & Whelan, "The Overnight Drift" (NY Fed SR917, 2020; *RFS* 2023). Almost 100% of the US equity premium was earned in a one-hour window, **2:00–3:00 a.m. ET** (around the European open). They attribute this to dealer inventory management after the NYSE close. — [NY Fed SR917](https://www.newyorkfed.org/research/staff_reports/sr917); [SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3560269)

**(c) Other time-of-day effects**
- Heston, Korajczyk & Sadka, "Intraday patterns in the cross-section of stock returns," *JF* 65(4), 1369–1407 (2010). Data: NYSE TAQ, 2001–2005, 13 half-hour intervals per day.
  - Short lags show reversal, from bid-ask bounce and liquidity imbalances lasting less than an hour.
  - Returns continue at **lags that are multiples of one trading day (13, 26, 39 … half-hours)**. This persists for at least **40 trading days** and is strongest in the first and last half-hours.
  - Volume, order imbalance, volatility and spreads have similar periodicity but do not explain the return pattern. Firm size, systematic risk and S&P 500 membership also do not explain it.
  — [Kellogg page](https://www.kellogg.northwestern.edu/academics-research/research/detail/2010/intraday-patterns-in-the-cross-section-of-stock-returns/); [UH PDF](https://www.bauer.uh.edu/departments/finance/documents/Heston_Korajczyk_Sadka_paper_UH.pdf); [EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:65:y:2010:i:4:p:1369-1407)
- The same half-hour seasonality appears in option straddle returns, concentrated in the first and last half-hour (Da, Filippou et al., "Intraday Option Return Predictability"). — [ND PDF](https://academicweb.nd.edu/~zda/IntraOption.pdf) (search extract only)
- Baltussen, Da & Soebhag, "End-of-Day Reversal" (SSRN 5039009, Dec 2024; rev. May 2025).
  - Individual stocks show sharp **reversals in the last 30 minutes**: intraday losers outperform intraday winners. The effect is distinct from market intraday momentum and comes mainly from positive price pressure on losers.
  - Proposed channels: attention-driven retail buying, and short sellers covering before the overnight period. The effect is stronger in stocks with low lending fees.
  — [SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5039009); [OptionMetrics summary](https://optionmetrics.com/research/a-soebhag-g-baltussen-and-z-da-end-of-day-reversal/); [EFMA 2024 PDF](http://www.efmaefm.org/0EFMAMEETINGS/EFMA%20ANNUAL%20MEETINGS/2024-Lisbon/papers/EndofDayReversal_withnames.pdf)
- Size of the end-of-day reversal: losers minus winners over the last half-hour is **3.78 bps/day**, value-weighted (t = 10.69, 1993–2019). A pre-registered replication finds about **3 bps/day** in S&P 500 stocks over 2023–2026. — [arXiv 2611.09286 replication](https://arxiv.org/pdf/2611.09286) (figure quoted by the replication, not verified in the original)

### Inferences
- Gao et al. define the "first half-hour" to include the overnight gap. Much of the signal may therefore be gap continuation rather than pure intraday momentum (see Section 4).
- The Gao et al. signal is the first half-hour, while the Baltussen et al. signal is the rest of the day; they are related but different. The Baltussen version points to hedging flows by options and LETF market makers. Those flows are much smaller on OMXS30 than on the S&P 500.
- I found no hit-rate (win-rate) figures in the extracts for Gao et al. or Baltussen et al. With R² of about 1.6–2.6%, the win rate is likely only modestly above 50% (inference, not sourced).

### Gaps
- The exact Gao et al. table values (t-stats, out-of-sample R², hit rate) could not be read because the PDF hosts were blocked.
- I found no exact HKS return magnitudes (bps per half-hour), only "several basis points."

## 2. Do results survive realistic costs (spread + 0.05–0.15% commission per side)?

### Takeaway
Almost certainly not for a retail trader, in their published form. The Gao et al. edge is about 2.6 bps per trade (6.67%/yr over about 252 trades). The only explicit cost adjustment found covers the bid-ask spread alone. Baltussen et al. say the strategy stays positive in S&P 500 futures at a one-tick cost but "might not be exploitable for many investors." A retail round trip of 10–30 bps in commission alone is 4–12 times the per-trade edge.

### Cited Findings
- Gao et al. (secondary summaries), 2005–2013: **7.96%/yr before costs vs 6.52%/yr after the bid-ask spread**. This deducts no commission, slippage or impact. Another summary gives 4.46% from 2001. — [Japan Market Notes](https://japanmarketnotes.com/research/irl-0650/); [GitHub review](https://github.com/8W9aG/open-familyoffice/pull/647)
- A reviewer estimate: at 1 bp each way, 252 round trips cost about 5%/yr, most of the gross return. This is the reviewer's arithmetic, not a result from the paper. — [GitHub review](https://github.com/8W9aG/open-familyoffice/pull/647)
- Baltussen et al. (2021), per a secondary summary: the strategy "might not be exploitable for many investors" after costs. In S&P 500 futures, the net Sharpe stays positive at a one-tick cost, a level only "advanced investors" achieve. — [GitHub review of Baltussen et al.](https://github.com/8W9aG/open-familyoffice/issues/1070)
- Zarattini et al. report their 19.6%/yr and Sharpe 1.33 **net of commission and slippage assumptions** for SPY. The exact per-share assumptions were not verified because the PDF was blocked. — [SFI](https://www.sfi.ch/de/publications/n-24-97-beat-the-market-an-effective-intraday-momentum-strategy-for-s-p500-etf-spy); [CXO](https://www.cxoadvisory.com/momentum-investing/complex-intraday-time-series-momentum-strategy-applied-to-spy/)
- Lou-Polk-Skouras note that trading costs would make overnight/intraday strategies "much less attractive"; the paper's argument is that the tug of war limits how well clienteles can exploit them. — [LSE PDF](https://personal.lse.ac.uk/polk/research/TugOfWar.pdf) (via search extract)
- HKS (2010) flag transaction costs as an important limit on tradability. Their suggested practical use is **timing trades to cut execution costs by about the effective spread**, rather than running a standalone strategy. — [Kellogg Insight](https://insight.kellogg.northwestern.edu/article/picking_up_pennies_for_profit); [UH PDF](https://www.bauer.uh.edu/departments/finance/documents/Heston-Korajczyk-Sadka-jf-2010-01-07.pdf)

### Inferences
- Gao rule at retail costs: 6.67%/yr gross over about 252 round trips is roughly 2.6 bps per trade. At 5–15 bps per side (10–30 bps round trip), annual cost would be about 25–76%. That turns a 6–7% gross edge into a large loss. The strategy is not viable at retail commission levels on single stocks or ETFs.
- End-of-day reversal (about 3–4 bps/day long-short, two legs) and the HKS periodicity (a few bps per half-hour) are smaller than one retail commission. They are useful only as **execution-timing filters** for trades made for other reasons.
- Strategies with fewer trades and bigger moves per trade (e.g., the Zarattini breakout, which trades only when price leaves the noise band) have a better edge-to-cost ratio. Their published net results assume US ETF cost levels (sub-cent spreads, near-zero commissions).

### Gaps
- No study found tests these strategies with explicit percentage commissions of 0.05–0.15% per side.
- I found no explicit cost analysis for any European or Nordic market.

## 3. Has the effect decayed after publication (2018–2026)?

### Takeaway
There is evidence of decay, but it comes mostly from practitioner and working-paper replications. Gao-type SPY momentum looked weak or negative in 2015–2020 per QuantConnect. The Zarattini strategy reproduces in-sample but weakens out-of-sample after May 2024. The overnight drift has been close to zero since 2021. End-of-day reversal appears to persist at about 3 bps/day.

### Cited Findings
- QuantConnect's recreation of Gao et al. finds "lower returns over our testing period," with a backtest **Sharpe of −0.628 for 2015–2020**. — [QuantConnect](https://www.quantconnect.com/research/15348/intraday-etf-momentum/) (practitioner backtest)
- Another secondary summary cites a Sharpe of about 0.9 before costs for 1993–2016 (t > 4). This conflicts with the paper's 1.08 for 1993–2013, but is consistent with some weakening when later years are added. — [QuantDecoded](https://quantdecoded.com/en/intraday-momentum-last-half-hour-effect) (secondary, unverified)
- Paz (SSRN 7290621) replicates Zarattini et al. with an in-sample Sharpe of 1.34 for 2015–2024. **Out of sample, May 2024 – Mar 2026, the Sharpe is 0.39**, and the decline is statistically significant. Candidate causes tested include microstructure changes and 0DTE options growth. — [SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7290621); [Swedroe summary](https://larryswedroe.substack.com/p/when-beat-the-market-meets-the-real)
- Delgado (SSRN 7323419) finds no immediate post-publication decay: Sharpe was about 1.06–1.28 for May 2024 – Aug 2025, followed by a "materially weaker recent regime." A practitioner replication reports −8.1% and Sharpe −0.46 for Sep 2025 – Aug 2026. — [SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7323419); [TestedAlpha](https://testedalpha.com/en/research/ssrn-4824172-spy-noise-area-intraday-momentum)
- A GitHub replication of Zarattini on futures found no post-publication edge in ES. NQ was positive but not significant (585 days, t = 1.37). — [GitHub VigorTas](https://github.com/VigorTas/beat-the-market-replication)
- Overnight drift: a 2026 Liberty Street Economics follow-up by the original authors says the 2:00–3:00 a.m. ET window, which used to earn about **3.7%/yr, has averaged close to zero since 2021**. — [NY Fed "The Disappearing Overnight Drift"](https://ideas.repec.org/p/fip/fednls/103479.html)
- A practitioner replication on five indices says the overnight-gap component of the Gao signal "has been shrinking since 2021." — [Krueger Algorithms](https://kruegeralgorithms.com/en/research/intraday-momentum-paper-replication) (blog, not peer-reviewed)
- End-of-day reversal persists at about 3 bps/day in 2023–2026 S&P 500 stocks. — [arXiv 2611.09286](https://arxiv.org/pdf/2611.09286)

### Inferences
- The most robust of these is the Baltussen et al. futures evidence (1974–2020, mechanism-based). Even so, it rests on hedging flows that change with options-market structure, e.g. 0DTE growth since about 2022. Any edge should be treated as regime-dependent.

### Gaps
- I found no peer-reviewed post-2020 out-of-sample test of Gao et al. on SPY.

## 4. European / Nordic evidence; single stocks vs index

### Takeaway
Intraday time-series momentum appears in most developed markets: 12 of 16 in Li, Sakkas & Urquhart (JFM 2022), with weak results in Austria, Canada, Ireland and New Zealand. A non-peer-reviewed DAX/FTSE replication finds the slope goes to zero once the overnight gap is removed. The only Sweden-specific evidence I found (student theses) shows **weak, non-robust intraday momentum in the OMXS30 and its constituents**.

### Cited Findings
- Li, Sakkas & Urquhart, "Intraday time series momentum: Global evidence and links to market characteristics," *Journal of Financial Markets* 57 (2022; online Jan 2021). Twelve of 16 developed markets show significant intraday time-series momentum. It is "economically sizable and statistically significant both in- and out-of-sample in most countries" and is weak in Austria, Canada, Ireland and New Zealand. — [EconPapers](https://econpapers.repec.org/RePEc:eee:finmar:v:57:y:2022:i:c:s138641812100001x); [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S138641812100001X); [Reading CentAUR](https://centaur.reading.ac.uk/95566/)
- In 8 of the 11 European markets in that sample, the **US** first half-hour return also significantly predicts the local last half-hour. — [Reading accepted version](https://centaur.reading.ac.uk/95566/1/Accepted-Version.pdf) (search extract)
- A Southampton PhD thesis (same research line) finds 12 of 16 markets significant. It mentions Sweden as an exception in first- vs last-half-hour mean returns ("excluding Spain and Sweden…"), which implies Sweden is in the sample. Sweden's predictive result was not visible. — [Southampton thesis](https://eprints.soton.ac.uk/452387/1/PhD_thesis.pdf)
- A thesis on the OMXS30 and its constituents (DiVA, 2024) reports **weak intraday momentum in the Swedish market**. Predicting the last half-hour from earlier intraday returns is **not robust across most stocks**, and the second-to-last half-hour is "generally ineffective" as a predictor. — [DiVA thesis](https://www.diva-portal.org/smash/get/diva2:1878991/FULLTEXT01.pdf) (student thesis; details from search extract)
- A Linnaeus University bachelor thesis notes that earlier Swedish studies "failed to find support" for intraday patterns, even though international studies confirm them. — [LNU thesis](https://lnu.diva-portal.org/smash/get/diva2:1986071/FULLTEXT01.pdf)
- A practitioner replication on DAX and FTSE finds that removing the overnight gap cuts the slope t-stat from **4.2 to 0.1 (DAX)** and **6.1 to about 0 (FTSE)**. Its conclusion is that "the effect is the overnight gap." — [Krueger Algorithms](https://kruegeralgorithms.com/en/research/intraday-momentum-paper-replication) (blog, unverified)
- A master's thesis on a Euro Stoxx 50 ETF (2019–2020) finds a positive first-to-last half-hour relation. — [Moser, AAU thesis](https://netlibrary.aau.at/obvuklhs/content/titleinfo/7301728/full.pdf)
- APAC: Limkriangkrai, Chai & Zheng (2023) find the effect in China and Japan, weak evidence in South Korea, and none in Hong Kong or Singapore. — [Monash OA PDF](https://researchmgt.monash.edu/ws/files/519509174/494419119_oa.pdf)
- Single stocks: HKS (2010) and the end-of-day reversal paper show that the stock-level patterns are periodicity and **reversal**, not momentum. Zeming Li reports cross-sectional first-half-hour predictability at the stock level. A UK/Brazil study links intraday cross-sectional patterns to institutional clientele. — [Kellogg](https://www.kellogg.northwestern.edu/academics-research/research/detail/2010/intraday-patterns-in-the-cross-section-of-stock-returns/); [SSRN EOD](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5039009); [Springer RQFA 2024](https://link.springer.com/article/10.1007/s11156-024-01319-8)

### Inferences
- For single OMXS30 stocks, Gao-style momentum is unlikely to work: the Swedish thesis finds no robustness, and the US stock-level evidence points to last-half-hour reversal rather than momentum.
- If any Gao-type signal exists in Sweden, it most likely comes from the overnight gap. That gap is partly driven by US and Asian moves after the Stockholm close.

### Gaps
- I could not find Sweden's coefficient or significance in Li-Sakkas-Urquhart.
- I found no peer-reviewed Nordic study, and no study of OMXS30 futures intraday momentum.
- The Swedish theses' sample periods and authors could not be extracted.

## 5. Does it require institutional infrastructure?

### Takeaway
No for the data, yes for the cost level. Gao et al. use half-hour bars, and Zarattini et al. use 1-minute bars with 30-minute decision points. Both rules are simple enough to run with 5-minute bars and a market-on-close order or a near-close exit. Baltussen et al. use futures, and profitability needs costs of about one tick, which is futures-level cost.

### Cited Findings
- Gao et al. form the signal from 30-minute returns on a liquid ETF (SPY) and hold for one half-hour. — [Alpha Architect](https://alphaarchitect.com/2014/08/attention-prop-traders-the-first-half-hour-of-trading-predicts-the-last-half-hour/)
- Zarattini et al. use 1-minute SPY data and check signals at :00/:30. They published open-source TradingView scripts, so the strategy can be implemented with retail tools. — [CXO](https://www.cxoadvisory.com/momentum-investing/complex-intraday-time-series-momentum-strategy-applied-to-spy/); [TradingView script](https://in.tradingview.com/script/OR2EflPg)
- Baltussen et al.'s evidence is on futures, and a positive net Sharpe needs costs of about one tick in S&P 500 futures. — [GitHub review](https://github.com/8W9aG/open-familyoffice/issues/1070)

### Inferences
- Latency is not a bottleneck: these are 30-minute-horizon signals. The bottleneck is round-trip cost versus a 2–5 bps edge per trade.
- On Nasdaq Stockholm, the closest equivalent to cheap ES/SPY execution would be OMXS30 index futures or a low-cost OMXS30 ETF/certificate with tight spreads. I have not verified their availability or costs here.

### Gaps
- I have not sourced OMXS30 futures/ETF spreads, retail broker commission structures or closing-auction mechanics.

## 6. Is HKS half-hour seasonality tradable after costs?

### Takeaway
There is no evidence that it is tradable as a standalone strategy for non-institutional traders. HKS frame its value as reducing execution costs by about the effective spread through timing. The gross edge is "several basis points" per half-hour.

### Cited Findings
- HKS: predictable returns are several bps within a half-hour, and transaction costs are an important limit. The practical application is timing trades to save about the effective spread. — [Kellogg Insight "Picking up pennies for profit"](https://insight.kellogg.northwestern.edu/article/picking_up_pennies_for_profit); [UH PDF](https://www.bauer.uh.edu/departments/finance/documents/Heston-Korajczyk-Sadka-jf-2010-01-07.pdf)
- The periodicity persists for at least 40 days and is concentrated in the first and last half-hours. It is also present in option straddles. — [EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:65:y:2010:i:4:p:1369-1407); [Da et al. options](https://academicweb.nd.edu/~zda/IntraOption.pdf)

### Inferences
- A retail trader can use the half-hour seasonality, or end-of-day reversal, as a tie-breaker for **when** to execute a swing trade they have already decided on. Examples: avoid buying at the open (Berkman et al.), and buy intraday losers near the close rather than at midday.

### Gaps
- I found no study that tests HKS seasonality net of costs on European or Nordic stocks.
- The HKS sample ends in 2005, and I found no post-2015 replication.

## 7. Implications for a retail trader on Nasdaq Stockholm (OMXS30 large caps)

### Takeaway
Nothing in the evidence supports a profitable retail intraday strategy on OMXS30 stocks from these effects. The Swedish evidence for intraday momentum is weak. The per-trade edges (about 2–5 bps) are far below retail round-trip costs (10–30 bps plus spread). Post-publication decay is documented for the US variants. The defensible uses are execution timing and, possibly, low-frequency index-level filters traded through futures.

### Cited Findings
- Swedish intraday momentum is weak and non-robust across stocks. — [DiVA thesis](https://www.diva-portal.org/smash/get/diva2:1878991/FULLTEXT01.pdf)
- The gross SPY edge is 6.67%/yr over daily trades, and only spread costs have been modelled. — [Japan Market Notes](https://japanmarketnotes.com/research/irl-0650/)
- The gap-driven nature of the signal in Europe is suggested by the DAX/FTSE results. — [Krueger Algorithms](https://kruegeralgorithms.com/en/research/intraday-momentum-paper-replication)
- Buying at the open carries a hidden cost from retail attention pressure. — [Berkman et al. 2012](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/F9AAD159B512C651F09D5D52011D88E0/S0022109012000270a.pdf/paying-attention-overnight-returns-and-the-hidden-cost-of-buying-at-the-open.pdf)
- Last-half-hour reversal favours buying the day's losers near the close. — [Baltussen-Da-Soebhag SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5039009)

### Inferences
- Cost hurdle: at 0.05% per side, a round trip costs 10 bps before spread; at 0.15%, 30 bps. A daily strategy (about 250 trades/yr) would need more than 25–75%/yr gross just to break even. No published time-of-day equity strategy comes close outside the US with US-level costs.
- If testing anyway, the cheapest test is Gao's rule on OMXS30 index futures, or on the index with 30-minute bars. Measure the "first half-hour" both from the prior close (gap included) and from the 09:00 open (gap excluded) to separate gap from momentum. Require out-of-sample results after 2018. Stockholm's 09:00–17:30 CET session overlaps with the US open at 15:30 CET, and Li-Sakkas-Urquhart find US first-half-hour spillover in European markets, so the US-open half-hour may be a more relevant predictor for the Stockholm close. (Session times are general knowledge, not sourced here.)
- For swing trades, combining an overnight-holding bias (Lou-Polk-Skouras, Kelly & Clark) with avoiding opening-auction buys (Berkman) costs nothing extra. These are the most transferable takeaways.

### Gaps
- No Nordic-specific overnight/intraday decomposition study was found.
- No net-of-retail-cost tests for any of these strategies were found.
- PDF hosts were blocked in this session, so table-level numbers (t-stats, hit rates, Sweden's coefficient in Li-Sakkas-Urquhart) remain unverified.
