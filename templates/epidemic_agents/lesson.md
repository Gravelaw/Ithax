# Epidemic among people

## The people

Component: `people`
Setting: `/initial`

1,000 people, each in one state: susceptible, infected or recovered. At the start 10 are infected. Each run follows every person, step by step, a tenth of a day at a time, so two runs differ by chance, and the results average 30 runs.

## Catching it

Component: `infection`
Setting: `/rate`

A susceptible person catches the infection through contact with infected people: the more of them, the likelier. Each infected person passes it on at 0.5 a day and stays infected for 4 days on average, so passes it to about 2 others while nearly everyone is still susceptible. That number, 2, is R0.

## Recovering

Component: `recovery`
Setting: `/rate`

An infected person recovers at 0.25 a day, so after 4 days on average, and cannot catch it again. The epidemic ends when no one is infected. Theory says about 200 of the 1,000 are never infected: the infection runs out of people to reach before everyone has had it.

## Exercise: fewer contacts

Component: `infection`
Setting: `/rate`

### Change

Set the parameter `beta` to 0.375 per day, a quarter fewer infectious contacts, and run again.

### Prediction

- [ ] About a quarter more people escape it: some 250.
- [x] About twice as many escape it: some 400.
- [ ] Nearly everyone escapes: the epidemic stops at once.

### Explanation

With a quarter fewer contacts R0 falls from 2 to 1.5, still above 1, so the epidemic still spreads but burns out sooner. The final-size formula gives about 406 never infected, twice as many as before: a small cut in contacts near R0 = 1 changes the outcome a lot.
