# Critic, second look

## Verdict

Every P0 and P1 reproduction I ran gave the seats' numbers; none is false. Three P0s and seven P1s are too high, and several proposed fixes are wrong, incomplete or too big.
Two P0s stand: AJRN-1 and AOPT-2. Both have a small fix that changes no stored number.
M23f should take eight small items and #887, then close.
No seat saw that a remote host with an older build is accepted.

I ran a clean copy of 840411f (`/tmp/council/critic2/tree`), except that the pages came from the existing `ui/dist`. My scripts are under `/tmp/council/critic2/`. PR 1015 (M21a) merged during this review and changed `front.py`, `report.ts` and `ResultsScreen.tsx`.

## P0 and P1 findings

| id | verdict | evidence | right severity | right fix | where |
|---|---|---|---|---|---|
| AJRN-1 | Holds; #805 was closed too early | x = 114, W212 in `summary.json`, not on the page. Nothing in `ui/src/results` reads `summary.warnings`. | P0 | Show run warnings above the headline and in the PDF; W212 replaces the headline. Change W210's advice in the same PR (see Missed 3). The 12 templates show one warning in total (W211, `staff_rota`), so this adds no noise there. | M23f, first; agree the file with M21a. Reopen #805 |
| AOPT-2 | Holds; the proposed fix is too big | Reproduced. Solving again with "one more" is also wrong as a rate: a limit of 0.05 cannot take one more. | P0 | Keep `dual` as it is and rename the heading "Goal change per unit more, at best". That is true of every valid dual: 836 checks at steps of 1 and 0.01, 129 differed from the dual, none beat it (`optimisation/dual_label.py`). Correct the sentence in spec 2 "Duals". Two-sided figures come later, as new fields. | M23f (S) |
| AOPT-1 | Holds; severity too high | The values shown are true and the plans feasible; the fault is that they are beaten. No template has a trade-off and I found no editor for one in `ui/src`, so it needs a file, the API or an assistant. | P1 | A second solve with the first goal held. In 60 random models dominated points fell from 5 of 402 to 0, for 1,320 solves instead of 780 (`optimisation/lex.py`). It must build on PR 1015: count the extra solves in its time shares, and keep the first plan, marked not proven, when time ends. A weight of 1e-4 also gave 0 with no extra solve, but it is a tuned number, not a guarantee. | M23f (S), on the new `front.py` |
| ARUN-8 | Holds; severity too high | Reproduced: 1.340 reused, 1.313 fresh. But the app cannot make a chain (AJRN-6), and it needs two builds with the same engine versions. | P1 | A hand-raised "results version" will be forgotten, and a commit misses uncommitted changes. Put a digest of Ithax's own `.py` files in the manifest and in `RESULT_KEYS`: 16 ms, automatic. Old runs lack it, so they are not reused. Not "no reuse across starts": spec 5 promises reuse. | M23f (S), with Missed 1; link #815 |
| AJRN-2 | Already tracked (#597); severity too high | Reproduced. The page shows "cabinets −20", so it is not silent, and #597 already says "a new decision's lower bound is 0". #600 says this part is not blocked. | P1 | The interface writes `lower: 0` when it adds a decision, and a blank reads "no lower limit". Do not change the format's default: saved models would change their answers. Drop the finding for negative decisions; free variables are legitimate. | M23f (S), split from #597 |
| ASIM-1 | Holds; the fix is incomplete | Reproduced. In case (b) time in the system would fall too, so leading with it would still praise the loss. | P1 | Order: a significant fall in items finished or rise in items lost comes first; then time in the system; then a station's wait. Attach a cause only for the same station. Amend "Results say why" in `canvas-interactions.md`, which asks for today's cause clause. | M23f (M) |
| ASIM-2 | Holds | Both false claims reproduced. Spec 4 defines the rule as W201's check, so the spec changes too. | P1 | After a run, also require unfinished work at the end. Created against finished: 20 of 20 here, 4,992 of 5,983 at a true load of 1.2, 5,978 of 5,983 at 0.9. Leave W201 before a run alone. | M23f (S) |
| ASIM-4 | Holds | 53.8% and 53.4% lost, only "bottleneck" said. The table does list the counts. | P1 | One finding for the lost share. Same PR as ASIM-2. | M23f (S) |
| ASIM-5 | Holds, narrowly | I tried to widen it: seven pulses at a step of 0.25 d. The one shorter than half a step was silent and wrong. Of six longer ones, five gave W212 and the sixth was exact (`simulation/pulse_wide.py`). | P1 | Warning on every time "off the grid" flags sound models. Warn only when an interval between two `time` thresholds holds no point of the half-step grid. Correct spec 5's "within about 2%". | M23f (S) |
| AJRN-5 | Holds | "990 stock_2" saved; an empty rate took "stock_2" in silence. | P1 | Insert where a name can stand: an empty field, or after an operator, "(" or ",". After a finished number, or after Enter, select. The seat's rule would stop the first click into an empty field, which `canvas-interactions.md` line 217 promises. | M23f (S) |
| ASIM-3 | Holds; the fix is wrong in part | Waits of 4.9, 18.4 and 51.8 h reproduced. | P1 | Do not withdraw the mean: that changes stored results and `/v1`. Do not solve rates through loops now: spec 1 documents the skip, and rule 7 bars home-made iteration. Use the unfinished work #819 adds, and say "still growing". The W210 advice goes now. | M21a, merge into #819 |
| ARUN-3 | Holds | 500 for a good project; then "Application startup failed", with a read-only and with a full folder. | P1 | A guard for each project in `start` and `find`. An index in memory can wait. | Beta, first item, with #812 |
| ARUN-1 | Holds; trigger overstated | Reproduced, but by 1,100 idle local connections. The handler is the real fault: any `OSError` moves a good list aside. The folders survive. | P2 | On `OSError`, answer an error and move nothing. Drop the connection limit and the rebuild. | Beta (S), same PR as ARUN-3 |
| ARUN-2 | Already tracked (#812) | Reproduced; the run stays "running", cancel is 409. | P1 | As proposed: skip a failed progress write, hold the final state. | Beta, comment on #812 |
| ARUN-11 | Already tracked (#844) | Reproduced with a named pipe; no real network drive was tried. | P1 | Look runs up through a map in memory, and check each folder once in its own thread. | Comment on #844; move it to beta after #812 |
| AOPT-3 | Holds | The page lists nine plans and only the first one's decisions. | P1 | As proposed. The data is in `summary.json` already. | M21a |
| AOPT-4 | Holds; severity too high | 4e-8 t lost. The tolerance is documented, and the same recipe in grams is right. | P2 | Load warning for a small non-zero limit, and never "fully used" when it is missed. Do not rescale rows by their limit: that can change which tied plan existing models return. | M26b, #855 |
| AOPT-5 | Holds; severity too high | A mean of 1.48e60 h warns by itself. The seat's better evidence is its 40 tests: means from 283 to 4,960 h for a true 886. | P2 | A caution below a stated count of failures. No refusal: spec 5 sets no minimum. | One issue with AOPT-6 and AOPT-7, near #983; later |
| AOPT-6 | Overstated | "The told order costs 98.0" leaves out the script's next figure: the best order costs 96.8, so the loss is 1.2%. For mean 50, sd 50 it is 2.8%. Only mean 10, sd 100 is bad (193 against 89). | P3 | One sentence with the share below 0. | As AOPT-5 |
| AJRN-3 | Holds, partly staged | The script edits a template and keeps its search. The page does recommend one doctor. | P1 | Name the limit, its value and what was reached. Do not drop the limit when arrivals follow the clock: that changes the user's model without a word. | M21c, with #824 |
| AJRN-4 | Holds, partly tracked | Reproduced; #803 gave "Try a change" to M21c, but no open issue title carries it. | P1 | The message arrives with AJRN-1 (W206 is in the run). The headline is fixed by ASIM-1's order if a share of time alone never leads. "Try a change" on both numbers: M21c. | M23f and M21c |
| AJRN-6 | Holds; severity too high | E185 reproduced. Only a file, the API or an assistant can make a chain today. | P2 | First, link to the last member and name it. A chain page can wait for #588. | M21a (S) |
| AJRN-7 | Holds; severity too high | Reproduced. "Nothing is stored" is decided, and a few numbers are retyped. The example's ten units entering the user's fit is the real fault. | P2 | Clear the example's other fields when the user edits one. Keep drafts in memory; that breaks no decision. Export later. | M21c |
| AJRN-8 | Already tracked (#610) | Reproduced. Journeys 3 and 20 are in the beta's set; #610 is in M29. | P1 | Split #610: name the bad cell, count by hour. | Beta |
| AUX-10 | Already tracked (#593, #595); severity too high | Same positions, 826 to 1,208 px. The answer exists; it is low on the page. | P2 | A comment on #593: answer, picture, numbers. | M21a |

## P2 and P3 findings, judged by reading only

| ids | verdict | where |
|---|---|---|
| ASIM-6 | Holds | The W210 wording goes with AJRN-1; whole periods to #823 |
| ASIM-7 | Holds; a step ten times shorter costs ten times the run. Prefer the half-step check | M26 |
| ASIM-8 | Documented choice | Drop |
| AOPT-7 | Holds, wording only | With AOPT-5 |
| AOPT-8 | Holds, but it fails loudly and the fix is untested | M26a |
| ARUN-4 | Holds; loses units on import | Beta, with ARUN-1 |
| ARUN-6 | Holds; two services on one folder is outside today's promise | Later |
| ARUN-9, ARUN-10 | Hold | Comments on #815 and #812 |
| ARUN-7, ARUN-12 | Hold, rare | M29 |
| AUX-2 and AJRN-9 | One fault, found twice | M21c, #597 |
| AUX-1, AUX-4 | Hold; an opening fit that hides blocks needs a decision | M21c, one issue |
| AUX-3, AUX-5, AUX-6, AUX-7, AUX-9 | Hold; AUX-3 is one line | M29: #614 and #615; AUX-5 to #596 |
| AUX-8 | Holds | #850 |
| AJRN-10 | Holds | M26a, with #835 |
| AJRN-11 | A feature, not a fault | Later |
| AJAX-1 to 8 | "Not now" is right. I repeated only one case of the array agents: equal to Mesa at every step (1,000 agents, one replication). | See below |

**JAX's "smallest first step" is not free.** Arrays instead of Mesa make Ithax the author of the agent engine. The seat bars a hand-written Euler loop under rule 7, then proposes this without raising the rule. It needs an owner decision, since M23's row says Mesa is "wrapped, never written". Place it in M26, beside ASIM-7.

## Plan

1. **M23f, eight items and then close.** The table has eleven rows for it; they make these pull requests, in order:
   1. AJRN-1, with W210's wording and AJRN-4's message.
   2. AOPT-2's heading.
   3. ARUN-8's digest, used for the remote host too.
   4. AJRN-2.
   5. AOPT-1.
   6. ASIM-2 with ASIM-4.
   7. ASIM-1.
   8. ASIM-5 and AJRN-5, as two small ones.

   #887 closes with ASIM-1, because its false sentence comes from the same function. Add nothing else.
2. **One owner for Results.** M21a is changing `ResultsScreen.tsx`, `report.ts` and `front.py`. Items 1, 2 and 7 change Results files, and item 5 changes `front.py`. Rule 2 forbids two milestones in one file. Either M21a builds those four under M23f's label, or it pauses on these files until they merge. I recommend the first.
3. **M21a gains three things only:** AOPT-3, AJRN-6's link and ASIM-3 inside #819. AUX-10 is a comment on #593.
4. **M21c comes before M21b,** as the journeys seat says, with #822 brought forward. Users who get a wrong first answer never reach the editing of indexed models.
5. **Beta:** ARUN-3, ARUN-1, ARUN-4, #812, #844 and half of #610. Move nothing else in.
6. **The interface.** The owner's "design changes look limited" is not answered by ten P2 rows. Show the owner the UX seat's mock and ask one question, before M21c starts and not during M21a. It is a design judgement that no user has tested.
7. **Issues.** `gh` lists 180 open ones. File at most twelve. Everything marked "tracked" or "merge" is a comment. File no parent and no "workflow" issue: each proposed workflow change is either a done-when line of one fix, or it is not needed.

## Missed by every seat

1. **A remote host with an older build is accepted (P1).** `runs/remote.py` compares `product_version`, which every build gives as `0.2.0.dev0`, and engine versions. The answer of e61ea2a, the build before the M23f fixes, passed for all five engines (`remote_old.py`, run twice). So a remote run can return the old wrong answers with no word. #815 names only the launcher and MCP. I tested the check, not a run over SSH.
2. **Issues were closed with their screen line unmet.** #803, #805 and #806 all say "In the interface: … Results", and Results shows no run warning. Closing needs a look at the named screen, or a browser test. Check the other closed M23f issues once.
3. **The fixes collide in meaning.** Showing all warnings (AJRN-1) puts "Lengthen 'warmup' and run again" at the top for overloaded models and one-day clinics, where it is wrong (ASIM-3, ASIM-6). Ship new words with it: "The numbers were still changing. If the queue keeps growing, a longer warm-up will not help."
4. **The assistant route was not attacked.** Trade-offs and chains can be made only by file, API or assistant, so several findings are first met there. One tester should walk "ask, run, explain" through MCP before the beta: does it repeat a raw dual, or pass on W212?

## Not checked

ASIM-7, ASIM-8 and all other P2 and P3 scripts, JAX's timings, a real SSH host, a real network drive, Windows and MCP. The seats' own fuzz counts (20 of 150, 27 of 344) were not repeated.
