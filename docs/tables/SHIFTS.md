# How far from a tie?

[Open the three-route exercise](SHIFTS.html) locally. Change the selected scenario with the arrow keys. The green bars show the new shares. A dark marker shows where each group started. Print from any selection to see every scenario.

The question here is whether a difference in rates survives a change in the groups being compared. **Share shifts** is a source companion to the desktop Mix Check tool. It uses the same row matching, count validation and rates. It can try distributions outside the line between the two observed mixes.

## The result turns on one route

Harbor Post recorded these fictional on-time deliveries.

| Route | A | B | Rate change | Starting share |
| --- | ---: | ---: | ---: | ---: |
| Town | 96 of 120 | 72 of 80 | +10 pp | 50% |
| Island | 36 of 60 | 65 of 100 | +5 pp | 40% |
| Ridge | 18 of 20 | 10 of 20 | −40 pp | 10% |

With each month’s own mix, A was 75% and B was 73.5%. Apply A’s shares to both months and B leads by 3.5 percentage points. Apply B’s shares to both and B leads by 2.5 points. Every blend between them still gives Ridge exactly 10% of the total.

1. Choose **Start**. With a 50/50 blend, A is at 73% and B at 76%.
2. Choose **Nearest tie**. Move 6% of all deliveries from Town to Ridge. Island stays at 40%. A and B now both reach 73.6%.
3. Choose **Lowest B − A**. A shift of 7% puts A ahead by half a point. **Highest B − A** moves 7% in the other direction and gives B a 6.5 point lead.

Why is 6% the least possible? Each percentage point shifted from Town to Ridge reduces the gap by half a point. No other transfer reduces it faster. Removing a three-point lead takes six points of share.

![Nearest tie with both months at 73.6% and the exact changes for all three routes](shares.png)

## Use the same files in both tools

To use a visual file picker, start [Table Reports](REPORTS.md) and choose **Share shifts**.
The example is built in. To also try the browser and terminal workflows with the same inputs,
generate the `SharePractice` folder as shown below.

The calculator and report generator use the Python standard library. They read two local files. The HTML requires no server, JavaScript or API key. From the source root, choose a fresh directory for the fictional inputs.

```powershell
python -I -S examples/share_shifts.py --example --samples SharePractice
python -I -S examples/share_shifts.py --example --details --check docs/tables/SHIFTS.html
```

In the desktop browser use **Data → Table Lens**. Open `Before.csv` in A and `After.tsv` in B. Match on **Route** and select **On time** for the count and **Sent** for the total in **Mix Check**. Move the slider to both ends to see why the two observed mixes cannot produce a tie.

Try a 5% transfer limit with the source companion. The common starting mix stays at 50/50. The following command writes a new summary report.

```powershell
python -I -S examples/share_shifts.py SharePractice/Before.csv SharePractice/After.tsv --key 1:2 --hits 2:3 --total 3:1 --move 5 --output five.html
```

The lowest possible gap is still +0.5 pp. The report includes the nearest tie and marks it outside this limit. To see the exact boundary, change the budget to 6% and include the source rows.

```powershell
python -I -S examples/share_shifts.py SharePractice/Before.csv SharePractice/After.tsv --key 1:2 --hits 2:3 --total 3:1 --move 6 --details --output six.html
python -I -S examples/share_shifts.py SharePractice/Before.csv SharePractice/After.tsv --key 1:2 --hits 2:3 --total 3:1 --move 6 --details --check six.html
```

## Bring your own public data

- Use UTF-8 CSV, TSV or two standalone `.octotable` snapshots. `--no-header` treats the first CSV or TSV row as data. Each `A:B` mapping gives the one-based column in each input. Repeat `--key` up to three times. Use distinct fields for the key, the count and the total.
- Use one row per group. Every group must appear once on both sides with a nonempty key, a positive total and a count from zero through that total. Use plain whole numbers. Exclude subtotal rows. Confirm the groups do not overlap and have the same meaning in both sources.
- `--blend` sets the starting fraction of B’s mix as a percent. Zero uses A, 100 uses B, and 50 is the default. `--move` sets the largest share that can move, in percent of the full population. Its default is 7. Both accept two decimal places.
- Console output and a default report include aggregate rates or gaps. These can still be sensitive. Only `--details` adds group keys, original counts, addresses, shares and fingerprints to HTML. It requires an output or check path. A byte match verifies that specific report, without opening it as a web page. The tool never updates an existing report.
- A successful calculation returns 0. With `--fail-on-tie` it returns 1 when equality is possible at or within the limit, including a starting tie. Bad inputs return 2. A mismatched report returns 3. Decisions use exact fractions. `minimum_input` is the smallest two-decimal budget that includes the tie, rounded **up** when necessary.

## Method and limits

Give group `i` the weight `wᵢ` in both tables and let `dᵢ` be its B rate minus its A rate. The common-weight gap is the sum of `wᵢ × dᵢ`. Weights must stay nonnegative and sum to one. Moving a share between groups counts once, so distance is half the sum of the absolute changes in weights.

To minimize the gap, send weight to a group with the smallest difference. Take it first from the group with the largest difference. After that source runs out, use the next largest. For a fixed amount, replacing any less effective transfer by this one can only reduce the gap. Reverse the order for the upper bound. Stop at the first zero crossing for the closest tie. If several allocations are equally effective the report shows one.

A group may end with zero share. There are no minimum quotas, integer headcount constraints or confidence intervals. A fractional shift describes a hypothetical population. It need not be achievable by reallocating individual people or deliveries. These comparisons cannot establish why any rate changed.

See the [finite comparison plan](SHIFTS-PLAN.md). Recompute the bounds and run the offline display check with the desktop dependencies installed.

```powershell
python -I -S examples/check_share_shifts.py --panel
python -I examples/check_shift_page.py
```

The [recorded comparison](shifts.json) checked both row orders. Of 8,750 budget cases, the lead could switch in 3,204. The sides started tied in 658 cases. Another 1,596 allowed a tie without a switch. A and B each stayed ahead in 1,646 cases. The comparison checked 1,250 distances to a tie and all 101 whole-number slider positions on the three-route example. The repeated environments use the same cases.
