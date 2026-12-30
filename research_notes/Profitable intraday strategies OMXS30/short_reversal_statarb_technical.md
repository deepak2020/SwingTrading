# Very short-horizon (5 min – 1 day) reversal, statistical arbitrage and technical day-trading rules in equities: evidence and net-of-cost profitability

> **How these notes were made (read first).** In this session, full-text fetches failed for every academic and replication host I tried: alexandria.unisg.ch, ucc.ie, arxiv.org, quantconnect.com, cxoadvisory.com, mql5.com and diva-portal.org. Those hosts are outside the session's allowed network, and they would need to be allowed to check the numbers against the full texts. So every figure below comes from web-search results: abstracts, journal or repository landing pages, and secondary summaries. Figures I could only find in secondary summaries are marked **(secondary)**. Specific parameters I could not find in any source are listed under Gaps, not given as facts. Unless I say otherwise, every academic result here is an **in-sample backtest**.

## Q1. Which strategy families survive retail costs (~0.1–0.3% round trip), and which work only for market makers / HFT?

### Takeaway
Almost nothing in this literature survives a 0.1–0.3% round-trip cost at horizons of minutes to an hour.
- **Intraday cross-sectional reversal (a)** and **futures/ETF-vs-basket lead-lag (c)** are mostly payments for providing liquidity, or edges that last seconds to minutes. They make money only for traders who earn the spread or pay only a few basis points: market makers and HFTs with co-location and rebates.
- **Intraday pairs trading (b)** loses more than half its gross profit at a 0.15% one-way cost. A one-hour execution delay turns it negative.
- **Technical day-trading rules (d)**: the best-known recent claims are Zarattini et al.'s ORB and VWAP papers. Independent replications say they lose most or all of their edge once spread and slippage are counted.

The candidates with the most credible evidence of positive net returns at slower or less frequent trading are:
- dual-class share mispricing traded only at wide gaps (≥1% bid-to-ask), and
- simple pairs strategies on a small exchange (Oslo, 15-minute bars).

Both still rest on in-sample academic backtests.

### Cited Findings
**(a) Intraday cross-sectional reversal / liquidity provision**
- Heston, Korajczyk & Sadka (2010) is in the *Journal of Finance* 65(4), pp. 1369–1407. They split the trading day into 13 half-hour intervals and run Jegadeesh (1990)-style cross-sectional regressions on NYSE TAQ data. — [EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:65:y:2010:i:4:p:1369-1407); [arXiv working paper](https://arxiv.org/pdf/1005.3535.pdf)
- HKS findings:
  - They confirm the well-known first-lag half-hour return reversal, which they link to bid-ask bounce and to "temporary liquidity imbalances lasting less than an hour".
  - Separately, they find significant return continuation at lags that are exact multiples of one trading day (the same half-hour on earlier days), lasting at least 40 trading days.
  - Firm size, systematic risk premia and S&P 500 membership do not explain the effects.
  - Volume, order imbalance, volatility and spreads show similar periodic patterns, but these do not explain the return patterns.
  - — [Kellogg summary](https://www.kellogg.northwestern.edu/academics-research/research/detail/2010/intraday-patterns-in-the-cross-section-of-stock-returns); [UH version of paper](https://www.bauer.uh.edu/departments/finance/documents/Heston_Korajczyk_Sadka_paper_UH.pdf)
- HKS sample period: 2001–2005, according to a Kellogg summary (secondary). — [Kellogg Insight](https://insight.kellogg.northwestern.edu/article/picking_up_pennies_for_profit)
- HKS on economic size and costs:
  - Using transaction prices, the predictable excess returns are "several basis points" per half-hour interval.
  - For medium and large stocks, one-way trading costs can be under 5 bp.
  - But the gap between the "Daily" and "Nondaily" strategies does **not** cover the cost of two round trips. In other words, it is a timing signal for traders who already have to trade, not a stand-alone retail strategy.
  - — [HKS paper (UH copy)](https://www.bauer.uh.edu/departments/finance/documents/Heston_Korajczyk_Sadka_paper_UH.pdf) (taken from a search snippet of the PDF)
- Short-term reversal as a return to liquidity provision:
  - Nagel (2012) links short-term reversals to liquidity provision.
  - Groot, Huij & Zhou say reversals mainly reflect price concessions paid to liquidity providers who absorb uninformed intraday trades.
  - In Groot, Huij & Zhou, transaction costs bite mainly because the strategies trade small caps too much.
  - — [Miwa, "Short-term return reversals and intraday transactions"](https://www.quantifiedstrategies.com/wp-content/uploads/2023/11/Short-Term-Return-Reversals-and-Intraday-Transactions.pdf); [EFMA 2011, "Another look at trading costs and short-term reversal profits"](https://www.efmaefm.org/0efmameetings/efma%20annual%20meetings/2011-Braga/papers/0259.pdf)
- An NBER working paper (w30917, "Reversals and the Returns to Liquidity Provision") notes that actively exploiting reversals "is certainly less profitable, as even liquidity providers incur transaction costs". — [NBER w30917](https://www.nber.org/system/files/working_papers/w30917/w30917.pdf)
- Overnight-to-intraday reversal: the cross-sectional volatility of overnight returns, a proxy for the uncertainty market makers face at the open, predicts how profitable the overnight-intraday reversal will be. — [EPFL seminar paper (Kosowski et al.), "Market Closure and Short-Term Reversal"](https://memento.epfl.ch/public/upload/files/PaperKosowski.pdf)
- Komarov:
  - Komarov's PhD thesis (Imperial College, 2017, "Empirical Asset Pricing in High-Frequency Markets") studies intraday momentum in time series and in the cross-section, using all common US stocks from 1993 to 2010.
  - A third-party summary says extreme morning winners **and** losers both earn positive returns in the 15:30–16:00 window.
  - The results are **gross**.
  - — [Komarov thesis (CORE)](https://core.ac.uk/download/110622491.pdf); [CXO summary](https://www.cxoadvisory.com/momentum-investing/intraday-stock-price-momentum-and-reversal-trading/) (secondary)
- A 2025 paper hosted at Notre Dame (Da et al.) documents sharp cross-sectional reversals in the **last 30 minutes** of the trading day. — [nd.edu EOD paper](https://www3.nd.edu/~zda/EOD.pdf); related: [Da, "A Closer Look at the Short-Term Return Reversal"](https://academicweb.nd.edu/~zda/Reversal.pdf)

**(b) Intraday pairs trading / statistical arbitrage**
- Bowen, Hutchinson & O'Sullivan (2010), "High-frequency equity pairs trading: transaction costs, speed of execution, and patterns in returns", *Journal of Trading* 5(3), pp. 31–38. — [EconBiz record](https://econbiz.de/Record/high-frequency-equity-pairs-trading-transaction-costs-speed-of-execution-and-patterns-in-returns-bowen-david/10003992724); [UCC working paper](https://www.ucc.ie/en/media/research/centreforinvestmentresearch/wp/PT2.5.pdf)
- BHO'S findings on FTSE 100 stocks:
  - A "moderate" 0.15% one-way cost cuts average net pairs profit to **less than half of gross**.
  - Delaying execution by one 60-minute interval greatly reduces gross profit and makes net profit **negative**.
  - About **75% of profits** come in the first and last trading hours, mostly the first.
  - — [CXO Advisory summary](https://www.cxoadvisory.com/technical-trading/success-factors-for-high-frequency-pairs-trading/) (secondary)
- Bowen & Hutchinson (2014) later describe the 2010 study as using only high-frequency data over a limited sample period. — [CORA UCC, "Pairs trading in the UK equity market: risk and return"](https://cora.ucc.ie/handle/10468/3319); [Eur. J. Finance 2016 version](https://ideas.repec.org/a/taf/eurjfi/v22y2016i14p1363-1387.html)
- Avellaneda & Lee (2010), "Statistical arbitrage in the US equities market", *Quantitative Finance* 10(7), pp. 761–782. Residual mean-reversion trading on daily data:
  - PCA-factor strategies: average annual Sharpe **1.44 over 1997–2007, net of transaction costs**, much stronger before 2003, and about 0.9 over 2003–2007.
  - Sector-ETF-factor strategies: Sharpe **1.1 over 1997–2007**, also weaker after 2002.
  - ETF strategies using volume ("trading time"): Sharpe **1.51 over 2003–2007**.
  - — [SSRN 1153505](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1153505); [NYU Scholars](https://nyuscholars.nyu.edu/en/publications/statistical-arbitrage-in-the-us-equities-market); [working-paper PDF](https://jeremywhittaker.com/wp-content/uploads/2021/03/AvellanedaLeeStatArb071108.pdf)
- Krauss (2017), "Statistical arbitrage pairs trading strategies: Review and outlook", *Journal of Economic Surveys* 31(2), pp. 513–545. It reviews profitability in light of market frictions. — [EconPapers](https://econpapers.repec.org/RePEc:bla:jecsur:v:31:y:2017:i:2:p:513-545); [FAU working paper 09-2015](https://www.iwf.rw.fau.de/files/2016/03/09-2015.pdf)
- According to a lecture summary of the Krauss working paper: the Gatev-Goetzmann-Rouwenhorst baseline becomes largely unprofitable after trading costs, and Do & Faff (2010, 2012) confirm a decline driven by more pairs that never converge. — [Krauss review summary (UW Warsaw)](https://www.wne.uw.edu.pl/download_file/6095/0) (secondary)
- Farago & Hjalmarsson (2019), *JFQA* 54(2), pp. 629–665, with funding from the Nasdaq Nordic Foundation:
  - If prices were truly cointegrated, pairs Sharpe ratios would be "too good to be true".
  - Empirically there is little evidence of cointegration. Pairs profits come from prices occasionally moving together over short spans.
  - — [IDEAS](https://ideas.repec.org/a/cup/jfinqa/v54y2019i02p629-665_00.html); [Nasdaq-hosted PDF](https://www.nasdaq.com/docs/Stock%20Price%20Co-Movement%20and%20the%20Foundations%20of%20Pairs%20Trading.pdf)
- From a search summary of Farago & Hjalmarsson: Sweden makes the heaviest use of dual-class shares in the world (La Porta et al. 1998), and **A-B share pairs fit the cointegrated model better** than pairs of different companies. — [Nasdaq-hosted PDF](https://www.nasdaq.com/docs/Stock%20Price%20Co-Movement%20and%20the%20Foundations%20of%20Pairs%20Trading.pdf) (snippet; I could not verify the details)
- **Dual-class arbitrage** (Schultz & Shive, *Journal of Financial Economics*, 2010):
  - 100 US dual-class pairs with equal cash-flow rights, 1993–2006.
  - **3,687** cases where one class's bid was at least 1% above the other's ask.
  - Buying the cheap class and shorting the dear class when the gap is large earns significant abnormal returns that appear to survive transaction costs.
  - Long-short arbitrage plays only a minor part in closing the gaps.
  - — [ScienceDirect (JFE)](https://www.sciencedirect.com/science/article/abs/pii/S0304405X1000156X); [Semantic Scholar](https://www.semanticscholar.org/paper/Mispricing-of-Dual-Class-Shares:-Profit-Arbitrage,-Schultz-Shive/2cf4434f317e1835355b769b6b99bfc411840db6)
- Dual-listed companies (Siamese twins): arbitrage earns abnormal returns of **up to almost 10% per year after transaction costs and margin requirements**. — [Review of Finance, "Risk and Return of Arbitrage in Dual-Listed Companies"](https://academic.oup.com/rof/article/13/3/495/1593469)

**(c) Index arbitrage / ETF vs futures / lead-lag**
- S&P 500 and Major Market (MM) index futures returns lead stock-market returns by about **5 minutes on average**, sometimes 10 minutes or more. Apparent intraday arbitrage profits largely reflect the lag between futures and the cash index. — [Daigler, "Intraday Stock Index Futures Arbitrage with Time Lag Effects"](https://faculty.fiu.edu/~daiglerr/pdf/intraday_SIF_arbitrage.pdf)
- S&P 500 futures vs SPDR ETF:
  - With transaction costs included, there are "very few profitable opportunities".
  - After the ETF was introduced, the share of positive arbitrage profits that survived a 2-minute execution delay fell from **48.39% to 25.32%**.
  - — [ResearchGate: "Index Arbitrage between Futures and ETFs: Evidence on the limits to arbitrage from S&P 500 Futures and SPDRs"](https://www.researchgate.net/publication/228880120_Index_Arbitrage_between_Futures_and_ETFs_Evidence_on_the_limits_to_arbitrage_from_SP_500_Futures_and_SPDRs); see also [ETF Arbitrage: Intraday Evidence](https://www.researchgate.net/publication/228259049_ETF_Arbitrage_Intraday_Evidence)
- Huth & Abergel (2014):
  - Their model predicts the next mid-quote move of a lagging stock from futures with about **60% accuracy**.
  - Still, the opportunities do not cover the cost of paying the spread with market orders.
  - — [CIRRELT-2022-29, "The Profitability of Lead-Lag Arbitrage at High-Frequency"](https://www.cirrelt.ca/documentstravail/cirrelt-2022-29.pdf)
- Alsayed & McGroarty (2014), S&P 500, FTSE 100 and DAX futures:
  - The lead-lag relationships last **fractions of a second**.
  - A simple algorithm exploiting them is reported to be robust to market impact and the bid-ask spread. That is an ultra-HFT setting.
  - — [Journal of Forecasting](https://onlinelibrary.wiley.com/doi/10.1002/for.2298)
- A 2025 arXiv preprint on Chinese index-futures calendar spreads (tick-by-tick) reports lead-lag trading profits after costs, with out-of-sample support. — [arXiv 2501.03171](https://arxiv.org/pdf/2501.03171)

**(d) Technical day-trading rules**
- "Does intraday technical analysis in the U.S. equity market have value?" (Marshall, Cahan & Cahan, *Journal of Empirical Finance*, 2008):
  - **7,846** popular technical rules tested on 5-minute SPDR data, 2002–2003.
  - Before correcting for data snooping, 163 rules were significant at 5%.
  - After bootstrap data-snooping corrections, **none** were profitable.
  - — [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0927539807000588)
- Schulmeister, S&P 500 futures, 1983–2000:
  - On 30-minute data, **2,580** rules averaged **8.8% per year gross and 4.3% net**.
  - On daily data the average was −5.9% gross.
  - Profitability of technical analysis has declined since the 1960s.
  - — [CXO "Market evolution to higher-frequency inefficiency?"](https://www.cxoadvisory.com/technical-trading/market-evolution-to-higher-frequency-inefficiency/); [Park & Irwin review](https://ageconsearch.umn.edu/record/37487/files/AgMAS04_04.pdf) (secondary)
- Neely (FX, not equities, used here as an analogue): intraday technical predictability is strong at zero cost, but excess returns are very sensitive to costs and liquidity. — [Neely, Warwick WP 99-14](https://warwick.ac.uk/fac/soc/wbs/subjects/finance/research/wpaperseries/wp99-14.pdf)
- ORB and VWAP (Zarattini et al.): see Q3. Independent replications find roughly zero or negative net returns.

### Inferences
- **Retail-viable (weakly):**
  - Slow-trigger relative value where the gap is large relative to the spread: dual-class A/B pairs at ≥1% bid-ask gaps, and possibly dual listings.
  - Using intraday patterns (HKS periodicity, first and last 30 minutes) to *time* trades you would make anyway, rather than as a stand-alone strategy.
- **HFT / market-maker only:**
  - Half-hour and sub-hour cross-sectional reversal.
  - Futures-to-stock and ETF-to-basket lead-lag.
  - Intraday pairs trading on large caps, where the edge sits mostly in the first hour and disappears with a one-hour delay.
  - The common thread: an edge of a few basis points per interval against a 10–30 bp round trip.
- At 0.1–0.3% round trip, a strategy needs an average **gross** move per trade well above 0.2% just to break even. Most edges in sections (a) and (c) are measured in single-digit basis points.

### Gaps
- I could not open the BHO'S paper. I believe the sample is FTSE 100 stocks at 60-minute frequency over one year (2007), but I could not verify the exact sample year or the gross/net return figures.
- I could not confirm Avellaneda & Lee's cost assumption (often quoted as 10 bp round trip) or their holding period (often quoted as days) from the sources I reached.
- Komarov: I found no net-of-cost results, and no separate published paper beyond the thesis chapter.
- I found no study of 5-minute cross-sectional reversal net of retail costs.

## Q2. Published gross and net returns, hit rates, holding periods, and decay

### Takeaway
Reported performance has decayed sharply over time:
- Avellaneda & Lee's stat-arb Sharpe ratios fell from about 1.4 before 2003 to about 0.9 over 2003–2007.
- The classic distance pairs strategy is largely unprofitable after costs once non-convergence rises (Do & Faff).
- ETF introduction roughly halved how long SPX futures-cash arbitrage opportunities persisted.
- Intraday technical rules were already insignificant by 2002–2003 once data snooping is corrected.

Hit-rate figures are rarely reported in the sources I could reach.

### Cited Findings
- **Decay of stat arb:**
  - PCA strategies: Sharpe 1.44 net over 1997–2007, but "much stronger performance prior to 2003", and about 0.9 over 2003–2007.
  - ETF strategies degraded after 2002.
  - — [SSRN 1153505](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1153505); [Stanford MS&E 448 report summarizing A&L](https://web.stanford.edu/class/msande448/2017/Final/Reports/gr5.pdf)
- **Pairs decay:** Do & Faff (2010, 2012) find pairs profits declining, mainly because more pairs fail to converge. The GGR baseline is largely unprofitable after costs. — [Krauss review summary](https://www.wne.uw.edu.pl/download_file/6095/0) (secondary)
- **Sweden, daily pairs:** a Lund thesis (2004–2014) finds pairs trading profitable, but much less so in later sub-periods. — [Lund thesis, "Pairs Trading: Evaluation of profitability and risks on the Swedish stock market"](https://lup.lub.lu.se/luur/download?func=downloadFile&recordOId=7370318&fileOId=7370368) (snippet)
- **Intraday pairs, sensitivity to costs and delay (BHO'S):** net is less than half of gross at a 0.15% one-way cost, net turns negative with a one-hour delay, and 75% of profit comes in the first and last hours. — [CXO summary](https://www.cxoadvisory.com/technical-trading/success-factors-for-high-frequency-pairs-trading/) (secondary)
- **Index arbitrage decay:** the share of profits surviving a 2-minute delay fell from 48.39% to 25.32% after SPDR was introduced. — [ResearchGate](https://www.researchgate.net/publication/228880120_Index_Arbitrage_between_Futures_and_ETFs_Evidence_on_the_limits_to_arbitrage_from_S&P_500_Futures_and_SPDRs)
- **Holding periods:**
  - HKS reversal: under 1 hour (temporary liquidity imbalances).
  - HKS continuation: same half-hour slot across days, up to 40+ days.
  - Futures-to-stock lead: about 5 minutes (Daigler) in older data, and fractions of a second in 2010s data (Alsayed & McGroarty).
  - — [HKS](https://www.kellogg.northwestern.edu/academics-research/research/detail/2010/intraday-patterns-in-the-cross-section-of-stock-returns); [Daigler](https://faculty.fiu.edu/~daiglerr/pdf/intraday_SIF_arbitrage.pdf); [Alsayed & McGroarty](https://onlinelibrary.wiley.com/doi/10.1002/for.2298)
- **Hit rates:**
  - Huth & Abergel: about 60% directional accuracy for lead-lag, yet unprofitable after the spread. — [CIRRELT-2022-29](https://www.cirrelt.ca/documentstravail/cirrelt-2022-29.pdf)
  - ORB on QQQ: a stop at the opening-range low is hit on about 64% of trades (blog). — [backtest.substack](https://backtest.substack.com/p/orb-breakout-qqq-backtest) (low-quality source)

### Inferences
- The decay matches arbitrage capital and HFT competition arriving. Anything whose edge shows up at minutes-to-seconds lags should be assumed fully competed away for a retail trader on Nasdaq Stockholm today.
- A high hit rate (~60%) does not make a strategy viable when the payoff per trade is smaller than the half-spread.

### Gaps
- Win rates, average trade size and holding period for BHO'S, Avellaneda & Lee and HKS were not in any source I could reach.
- I found no published post-2015 out-of-sample update of Avellaneda & Lee or of HKS.

## Q3. Zarattini et al. ORB and VWAP papers: rules, costs, markets, independent replications

### Takeaway
The three Concretum / Bear Bull Traders papers report spectacular in-sample backtests on US equities and QQQ/TQQQ, 2016–2023 or 2018–2023. They model **commission only, with no spread or slippage**.

Independent replications fall into three groups:
- They reproduce the **gross** results.
- They find that QQQ ORB breaks even at about 2.2¢ per share of slippage.
- They find that Stocks-in-Play ORB **loses money in every year** once quoted spreads are charged (average trade −0.20% to −0.235%).

VWAP-trend replications report much larger drawdowns. Treat all three papers as unproven for net retail use.

The older peer-reviewed ORB paper (Holmberg, Lönnbark & Lundström 2013) is on **crude oil futures**, not equities.

### Cited Findings
**Zarattini & Aziz (2023), "Can Day Trading Really Be Profitable?" (SSRN 4416622)**
- Rule: a 5-minute ORB on QQQ and TQQQ.
- Sample: 1 Jan 2016 – 17 Feb 2023 (the abstract says the period includes two bear markets).
- Reported returns: **676% on QQQ** and **1,484% on TQQQ**.
- — [SSRN 4416622](https://papers.ssrn.com/abstract=4416622); [QuantInsti, "Behind the 1,484% backtest"](https://www.quantinsti.com/articles/opening-range-breakout-strategy/); [Retail Traders Repository summary](https://retailtradersrepository.substack.com/p/trading-research-paper-can-day-trading-really-be-profitable)

**Independent replication of the QQQ ORB (Brusco, GitHub)**
- **Breaks even at about 2.2¢ per share of slippage.**
- Final equity is below the paper's.
- An NQ-futures confirmation filter is significant per trade (t = 2.05), but **76% of its P&L comes from 2022 alone**.
- Includes a placebo control and bootstrap confidence intervals.
- — [github.com/giovannibrusco/zarattini-2023-orb-qqq](https://github.com/giovannibrusco/zarattini-2023-orb-qqq)

**Other non-academic QQQ / index ORB tests (low-quality sources)**
- An MQL5 blog replicating the ORB on five index CFDs: "gross reproduced, net zero". — [MQL5 blog](https://www.mql5.com/en/blogs/post/776235) (CFDs, not the paper's instrument)
- A stop at the opening-range low cuts CAGR from 19.0% to 7.9%. — [backtest.substack](https://backtest.substack.com/p/orb-breakout-qqq-backtest)
- No reliable edge on three liquid names at a 0.02% cost. — [ProFlex Finance](https://proflexfinance.com/insights/opening-range-breakout-strategy)

**Zarattini, Barbon & Aziz (2024), "A Profitable Day Trading Strategy for the U.S. Equity Market" (SSRN 4729284; Swiss Finance Institute RP 24-98)**
- Rule: a 5-minute ORB applied only to "Stocks in Play", meaning stocks with unusually high activity, often news-driven.
- Screen: opening price above $5 and 14-day average volume of at least 1,000,000 shares.
- Sample: US stocks, 2016–2023.
- Reported results for the top 20 Stocks-in-Play portfolio: **net total return above 1,600%, Sharpe 2.81, annualized alpha 36%**.
- — [SSRN 4729284](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4729284); [IDEAS SFI RP 24-98](https://ideas.repec.org/p/chf/rpseri/rp2498.html); [Concretum page](https://concretumgroup.com/a-profitable-day-trading-strategy-for-the-u-s-equity-market/)

**Replications of the Stocks-in-Play ORB**
- QuantConnect recreation: Sharpe about 2.4 (2.396), beta −0.042, against SPY's 0.836. I could not confirm what it assumed about slippage. — [QuantConnect research 18444](https://www.quantconnect.com/research/18444/opening-range-breakout-for-stocks-in-play/)
- Critical replication by Elangovan (2026, Zenodo), "The Opening-Range Breakout on Stocks in Play: The Edge Is Real, the Profits Are Not":
  - With the paper's commission-only costs, the code reproduces about **+2,670%, Sharpe 1.86**.
  - With spreads taken from quotes, the average trade is **−0.200% and −0.235%** in the two test periods. **Every year is negative**, and the strategy as sized in the paper loses nearly all its capital.
  - Limit orders halve the cost, but they fill mainly on failed breakouts, which removes the pre-cost edge.
  - On 1-minute bars, how ambiguous bars are counted swings the results "enormously".
  - — [Global Research Space listing of the Zenodo paper](https://globalresearchspace.com/space?star=W7253164523)
- Tradoki blog:
  - The word "slippage" never appears in the 2024 paper, which prices commission only.
  - A separate study of 3,106 measured real fills found a median slippage of 0.00 versus the breakout level, with a fat tail on fast breaks, and called the strategy roughly breakeven.
  - — [Tradoki blog](https://blog.tradoki.com/posts/opening-range-breakout-stocks-in-play-research) (non-academic)
- Another GitHub project labels the ORB as having failed out of sample once slippage is added. — [github.com/OMV0601/ORB](https://github.com/OMV0601/ORB) (secondary characterization)

**Zarattini & Aziz (Nov 2023), "Volume Weighted Average Price (VWAP): The Holy Grail for Day Trading Systems" (SSRN 4631351)**
- Rule: long when price is above the intraday VWAP, short when below (VWAP trend-following).
- Instruments: QQQ and TQQQ.
- Sample: 2 Jan 2018 – 28 Sep 2023.
- Results, net of commissions:
  - $25,000 grew to $192,656 on QQQ (**+671%**, Sharpe about 2.1).
  - $25,000 grew to $2,085,417 on TQQQ.
  - Buy-and-hold QQQ returned +126%, with a 37% maximum drawdown and Sharpe 0.7.
- — [Concretum paper page](https://concretumgroup.com/volume-weighted-average-price-vwap-the-holy-grail-for-day-trading-systems/); [Bear Bull Traders](https://bearbulltraders.com/?p=2606339); [Concretum papers list](https://concretumgroup.com/papers/)

**VWAP replications**
- A QuantConnect forum thread is titled "Bear Bull Traders' paper on 'The Holy Grail': not so fast". — [QuantConnect forum 16706](https://www.quantconnect.com/forum/discussion/16706/bear-bull-traders-039-paper-on-quot-the-holy-grail-quot-not-so-fast/)
- A QuantConnect strategy report for a QQQ VWAP-trend implementation shows a **49.0% drawdown**. — [QuantConnect VWAP_trend report](https://www.quantconnect.com/reports/2dd44a5c1394e0ba3de9c7f4d7dc0716)

**Holmberg, Lönnbark & Lundström (2013), "Assessing the profitability of intraday opening range breakout strategies"**
- Published in *Finance Research Letters* 10(1), pp. 27–33; earlier Umeå Economic Studies 845 (2012). The authors are Swedish (Umeå).
- Tests ORB on **US crude oil futures, 1983–2011**. It finds significant profitability, mostly generated in the last decade of the sample (secondary).
- — [IDEAS](https://ideas.repec.org/a/eee/finlet/v10y2013i1p27-33.html); [Umeå WP (Scribd)](https://www.scribd.com/document/379473323/102002-ues845-pdf)
- A follow-up paper in the same research line (volatility-state ORB) reports a difference of about **200 bp per day** in average returns between the highest and lowest volatility states for crude oil. — [Umeå Economic Studies 948 (Scribd)](https://www.scribd.com/document/680447288/195397-ues948) (snippet)

### Inferences
- The Zarattini papers' edge per trade is small relative to the cost of crossing the spread on gappy, news-driven Stocks in Play. Their headline returns depend heavily on leverage, on TQQQ and on the strong 2016–2023 Nasdaq trend. All three papers are in-sample, written by authors with commercial ties to a day-trading education firm, and do not model spread or slippage.
- At a 0.1–0.3% round-trip cost, breakeven for QQQ ORB is about 2.2¢ per share. At a QQQ price around $300–500 that is roughly 0.5–0.7 bp. So **any retail cost level in this range wipes out the reported edge**. On OMXS30 stocks, where spreads are often 3–10 bp, the situation would be worse.
- Holmberg et al. is the only peer-reviewed ORB test I found. It is a commodity-futures result and should not be transferred to equities without a new test.

### Gaps
- **Not verified from full text** (believed to be in the 2024 Stocks-in-Play paper): opening range = first 5 minutes; trade in the direction of the first candle; stop = 10% of the 14-day ATR; risk 1% of equity per trade; maximum 4× leverage; exit at the close; commission $0.0035 per share; Stocks in Play ranked by relative volume ≥100%, with the top 20 traded. The Zenodo critique confirms that costs were commission-only.
- The exact commission assumptions in the 2023 QQQ ORB paper and in the VWAP paper, and whether the VWAP paper uses 1-minute bars, need checking against the full text (SSRN was not fetchable).
- Hit rates: the Zarattini papers' win rates (believed to be below 50% with large winners) were not confirmed.
- I found no peer-reviewed replication of any of the three Zarattini papers. The replications are on GitHub, Zenodo and blogs.
- I found no academic tests of RSI, MACD, pivot or VWAP rules specifically on equity intraday data beyond the data-snooping study (Marshall et al.: SPDR, 2002–2003, which included many rule families).

## Q4. Credible evidence of profitable intraday rules on Nordic stocks?

### Takeaway
The evidence is thin, mostly from student theses, and generally gross of costs:
- **Oslo:** the one peer-reviewed intraday study I found (Mikkelsen & Kjærland 2018, 15-minute bars, 2012–2016) finds simple pairs trading on the 100 most liquid stocks still profitable, especially with short formation windows.
- **Stockholm:** the evidence is a 2014 master's thesis on OMXS30 futures (RSI plus breakout), which **excludes costs**, and a Lund essay on intraday patterns (2010 data).
- **Sweden's dual-class A/B shares** are structurally the most promising Nordic relative-value niche. I found no Swedish net-of-cost intraday A/B study.

### Cited Findings
- **Oslo, Mikkelsen & Kjærland (2018)**, "High-frequency Pairs Trading on a Small Stock Exchange", *International Journal of Economics and Financial Issues* 8(4), pp. 78–88:
  - Data: the 100 most liquid Oslo Børs stocks, **15-minute** intervals, **Jan 2012 – Mar 2016**, using the distance and cointegration approaches.
  - Shorter formation and trading periods do better, and a simple static pairs strategy "still is profitable" at high frequency.
  - Performance is better in bull markets than in sideways, volatile markets.
  - — [Journal page](https://www.econjournals.com/index.php/ijefi/article/view/6478); [CORE reader](https://core.ac.uk/reader/225907550)
- Other papers citing Mikkelsen & Kjærland:
  - The long leg contributes more profit than the short leg.
  - Formation windows of 2, 4 and 6 weeks, with 1, 2 and 3-week trading periods.
  - In a citing paper's comparison, monthly after-cost returns are about 0.1% for distance and 0.1–0.15% for cointegration, against 1% for a PCI model. It is unclear whether these figures come from M&K or from the citing authors.
  - — [Managerial Economics 2019, 20(2)](https://journals.agh.edu.pl/manage/article/download/3801/2461/15540); [Vilnius Tech JBEM](https://journals.vilniustech.lt/index.php/JBEM/article/download/25746/13398/119088)
- Oslo, Norwegian seafood pairs (Mikkelsen 2018, *Applied Economics* 50(3)): non-convergence of pairs is high under both the distance and cointegration approaches. — [Taylor & Francis](https://www.tandfonline.com/doi/abs/10.1080/00036846.2017.1321837)
- Oslo theses on high-frequency pairs trading (NHH/BI and OsloMet; the OsloMet one is on US stocks). — [Brage BIBSYS](https://brage.bibsys.no/xmlui/handle/11250/221265); [OsloMet ODA](https://oda.oslomet.no/handle/10642/7098)
- **Stockholm:**
  - A 2014 master's thesis (diva-portal) applies the Kelly criterion to an intraday **OMXS30 index futures** strategy based on RSI and a daily breakout. It reports positive returns, but the headline results **exclude transaction costs**. — [DiVA thesis diva2:812697](https://www.diva-portal.org/smash/get/diva2:812697/FULLTEXT01.pdf)
  - A Lund master's essay uses 15-minute data for OMXS30 constituents, July–December 2010. It finds intraday patterns in returns and trading activity that suggest liquidity demand can be predicted during the day. — [Lund LUP 1973850](http://lup.lub.lu.se/student-papers/record/1973850/file/1973852.pdf)
  - Daily pairs trading in Sweden (Lund thesis, 2004–2014): profitable, but much weaker in later periods. — [Lund LUP 7370318](https://lup.lub.lu.se/luur/download?func=downloadFile&recordOId=7370318&fileOId=7370368)
  - An Uppsala thesis tests pairs trading on Swedish **dual-class** stocks with daily data starting in 1962. It reports that lower-frequency strategies did better (snippet only). — [Uppsala DiVA 1868382](https://www.diva-portal.org/smash/get/diva2:1868382/FULLTEXT01.pdf)
- **Helsinki:** a paper on the Helsinki Stock Exchange ranks statistical arbitrage as the best of the HFT strategies it evaluates. Its evidence base is unclear (academia.edu). — [academia.edu](https://www.academia.edu/98142393/Evaluating_performance_capacity_of_high_frequency_trading_strategies_based_on_comparative_ratios_and_market_inefficiency_at_Helsinki_Stock_Exchange)
- **Baltic analogue:** high-frequency stat-arb on 14 OMX Baltic stocks. — [Springer chapter](https://link.springer.com/chapter/10.1007/978-3-319-46254-7_17)
- **Copenhagen:** I found no intraday stat-arb or technical-rule study. A 2026 arXiv paper on Nordic correlation regimes uses only daily index data. — [arXiv 2601.06090](https://arxiv.org/pdf/2601.06090)
- **Nordic link to the ORB literature:** Holmberg, Lönnbark & Lundström are at Umeå University, but they tested crude oil futures, not Nordic equities. — [IDEAS](https://ideas.repec.org/a/eee/finlet/v10y2013i1p27-33.html)

### Inferences
- No source I found shows a retail-implementable intraday rule on Nasdaq Stockholm, Helsinki, Copenhagen or Oslo stocks that is profitable **net of realistic costs and out of sample**. The Oslo pairs result is the strongest, but it is in-sample, 2012–2016, and its cost treatment is unclear.
- Swedish A/B share pairs, such as Investor A/B, Ericsson A/B, Volvo A/B and SCA A/B, are the most plausible Nordic setting for a cost-aware, gap-triggered relative-value strategy. This follows from the Schultz & Shive design and from the evidence that A-B pairs fit cointegration well. But it is untested at intraday frequency in the sources I found, and the less liquid share class (often A) would carry wide spreads.
- Any OMXS30 intraday rule should be re-tested on tick or 1-minute data, with quoted spreads, Nasdaq Nordic auction mechanics (opening and closing call auctions) and broker minimum fees.

### Gaps
- I could not read the full text of the Mikkelsen & Kjærland paper, so its return levels, cost assumptions and Sharpe ratios are not verified.
- I found no SSE, Hanken or Uppsala thesis testing ORB, VWAP or intraday reversal on Nasdaq Stockholm stocks net of costs. The search engine may have missed some; DiVA and LUP were not fetchable.
- I found no study of Nordic futures-to-stock or ETF-to-basket lead-lag (for example OMXS30 futures vs constituents, or XACT OMXS30 vs basket).
