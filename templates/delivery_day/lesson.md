# A day of deliveries

## The six customers

Component: `school`

A bakery delivers trays of bread to six customers. Each is a stop, with its place in km east and north of the bakery, the trays it wants and the 10 minutes a delivery takes. Two of them have a time: the school takes its bread between 7:00 and 7:30, and the cafe between 8:30 and 8:45. A van that comes too early waits. One that comes too late breaks the plan.

## The vans

Component: `van`

There are three vans, all alike, so they are one line of the model with a count of 3. A van holds 10 trays, drives 30 km in an hour and leaves the bakery at 7:00 or later. A van that goes out costs £40 for the day, and £1 for each km. One that stays at home costs nothing, so the plan may leave it there.

## Which van, and in what order

Component: `bakery`

Every route starts and ends at the bakery. The customers want 22 trays, so two vans of 10 are not enough and all three go out. That leaves two questions: who shares a van, and in what order it goes round. Six stops already allow thousands of plans, and each stop more multiplies them. So the engine searches: it improves one plan step by step until nothing gets better.

## The best plan found

Component: `kiosk`

The plan costs £185.79: three vans at £40, and 65.8 km. One van does the school and the hotel, one the cafe, the office and the market, and one the kiosk alone. Results draws the routes and lists the time at each stop. It says "the best plan found", because a search proves nothing. For six stops a computer can also try every plan, and none is cheaper.

## Exercise: larger vans

Component: `van`

### Change

Set the van's capacity from 10 to 12 trays, at the same price, and run again.

### Prediction

- [ ] Nothing changes: every van already has room to spare.
- [ ] The cost falls by about £4: the same three vans drive a little less.
- [x] The cost falls by about £44: two vans carry everything, and the third stays at home.

### Explanation

Two vans of 12 hold 24 trays, enough for the 22. The third stays at home, which saves its £40. The two also drive 61.4 km in place of 65.8, so the day costs £141.45. One van is now full with 12 trays and the other has 10. The number of vans is often what costs most, so look at it before the kilometres.
