# AI usage

**Tools:** Claude, which wrote and ran the Python analysis code, built the Monday screen, and drafted the report.

**Delegated to Claude**
- **Linked-account detection.** Claude looked for accounts placing the same bet within seconds of each other at near-max stakes, and only grouped them when a second signal agreed (same signup window and region, or the same unusual behaviour such as courtsiding). I reviewed the six-account NJ cluster myself in the raw bets: same bets within 25 seconds, all opened 9–12 Aug.
- The data handling, the fair-line, prop and SGP models, the Monday screen's HTML, and first drafts of the report.

**Done myself**
- Gave the signals for separating sharp accounts from lucky ones: betting close to news or tip-off, stake size, and consistently beating the closing line.
- Checked the book ranking against how real markets work: the lowest-vig book that moves first is the sharp reference, the way Pinnacle typically is (even though they aren't always the holy grail). I agreed with the 90/10/0 weights after seeing that BOOK_A's price leads the other two.
- Reviewed the linked-account cluster and the final outputs before submitting.

**Where the AI was wrong, and how it was caught**

After the first full pass, I had Claude run an adversarial re-audit of its own work: re-check every assumption and look for traps it had missed. I then reviewed what it found. It caught four real mistakes, all now fixed in the code and answer files:

- **Fair price ignored public news until the books moved.** Omar Fitzroy was ruled OUT at 23:15:00, but BOOK_A didn't re-price until 23:19. The first pass judged bets against book prices only, so five sharp bets on OMA placed in those minutes looked fair. The news was already public, so we could have known. Bets in a news window are now judged against the post-news price, which adds 5 bad bets ($9,750 staked, −$11.1k).
- **Feed noise was overstated.** BOOK_B's noise was measured *before* throwing out its swapped ticks, which inflated it from 2× BOOK_A to 3×.
- **Totals uncertainty was overstated.** σ for game totals used the raw season sd (20.3). That counts matchup differences the line already knows about. With team scoring levels removed it is 17.8.
- **Quotes gave recreational customers a better price than our own board.** They were quoted at a 4.5% hold on props when our −115 board is closer to 7%, which is margin given away to price-insensitive customers. Linked accounts were also capped per account instead of as one customer.

The re-audit also raised the bad-bet cutoff from 1.5% to 2% edge, because smaller gaps are within the error of our own fair line. It checked the prop model against all 606 props we offered this weekend: predicted and actual hit rates matched, so that category stayed.

The lesson I took from it: the first answer looked complete and internally consistent, and it was still wrong in places. Asking the AI to attack its own work, then checking the findings against the raw data, is what found them.
