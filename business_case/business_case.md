# MandiPulse — Business Case

> Fill every `[ ]` with numbers from **real** data (`python business_case/compute_uplift.py ...`),
> never from the sample data.

## 1. The problem

Onion, tomato and potato prices swing sharply between mandis and from week to week.
A farmer usually sells at the nearest mandi on the day the crop is ready, without seeing what
other mandis are paying. The government publishes daily prices from thousands of mandis on
Agmarknet / data.gov.in, but the data is raw and hard to act on.

## 2. Who it's for — persona

**Ramesh, onion farmer near [home mandi], [state]**
- Grows [ ] acres; sells about [ ] quintals per season in loads of ~40 quintals
- Hires a tempo / shares a truck to reach the mandi
- Today: sells at the nearest mandi; finds out the price only when he arrives
- Needs: one number — *"where should I take this load this week, and is it worth the trip?"*

Secondary user: an **FPO manager** who pools produce from 200–500 farmers and decides where to
send trucks.

## 3. KPIs

| KPI | Definition | Why it matters | Current value |
|---|---|---|---|
| Net gain vs home mandi | (best mandi price − home price − transport) ₹/quintal | The money left on the table | ₹[ ]/qtl |
| Price volatility (CV) | 28-day std dev ÷ mean, per mandi | Risk of selling on a bad day | [ ]% |
| Alert lead time | Days between an alert and the price normalising | How useful the warning is | [ ] days |

## 4. What the data shows

- Over the last 7 days, the price gap between the dearest and cheapest [crop] mandi in [state]
  was ₹[ ]/quintal ([ ]%) — `sql/01_mandi_price_gap.sql`
- [Crop] prices are typically [ ]% above average in [month] and [ ]% below in [month] —
  `sql/02_seasonal_pattern.sql`
- [n] price spikes/crashes were flagged in the last 28 days — `price_alerts` table

## 5. Recommendation

> A farmer near **[home mandi]** earns about **₹[ ]/quintal more** by selling [crop] at
> **[best mandi]** ([ ] km away) instead of locally — roughly **₹[ ] per 40-quintal load** after
> transport (prices averaged over the 28 days to [date]).

For an FPO moving [ ] quintals a season, that is ₹[ ] lakh of extra income for its members.

**Next step:** pilot a weekly WhatsApp message ("best mandi this week") with one FPO and
measure how many members change where they sell.

## 6. Assumptions and limits

- Prices are Agmarknet **wholesale modal** prices, not what the farmer actually receives.
- Transport cost of ₹[ ]/quintal/km is an assumption — confirmed with [source].
- Mandi fees and commission agent charges differ by state and are [included / not included].
- No arrival volumes in this dataset — a mandi with a high price may not absorb a large extra load.
- Some mandis don't report every day; averages use only the days reported.
