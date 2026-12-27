# Drug infusion

## The infusion bag

Component: `bag`
Setting: `/initial`

A bag holds 1000 mg of a drug. A stock is an amount that builds up or drains away, like water in a bathtub. The drip moves 10 mg an hour out of the bag at a steady rate, so after 48 hours the bag holds 1000 - 480 = 520 mg.

## The drug in the body

Component: `body`
Setting: `/initial`

The drug enters the body through the drip and leaves as the body clears it. Clearing is a feedback: the more drug in the body, the faster it leaves, at 0.2 of the amount each hour. The amount rises until clearing matches the drip: 0.2 times the amount equals 10 mg an hour, so it settles at 50 mg.

## The body clears it

Component: `elimination_flow`
Setting: `/rate`

This flow carries the drug from the body to the eliminated stock at 0.2 times the amount in the body. Every milligram that left the bag is either still in the body or eliminated: after 48 hours, 50 mg in the body and 430 mg cleared.

## Exercise: double the drip

Component: `infusion`
Setting: `/rate`

### Change

Set the parameter `infusion_rate` to 20, so the drip runs twice as fast, and run again.

### Prediction

- [ ] The amount in the body stays about 50 mg: the body clears it faster.
- [x] The amount settles at about 100 mg, twice as much.
- [ ] The amount keeps rising for as long as the drip runs.

### Explanation

The body settles where clearing matches the drip. Clearing is 0.2 times the amount, so with a drip of 20 mg an hour the amount settles at 20 / 0.2 = 100 mg: twice the drip gives twice the level. The bag, emptied twice as fast, holds 40 mg at the end.
