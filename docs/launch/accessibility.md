# Launch check: accessibility, WCAG 2.2 AA (build plan section 11)

**Result: no automated failures on any page or journey, at phone and desktop sizes. We found and fixed 3 issues. A check by a person using a screen reader is still to come.**

Checked 18 December 2026 with [axe-core](https://github.com/dequelabs/axe-core) 4.14.1, run in Chromium on the WCAG 2.0, 2.1 and 2.2 A and AA rules, and with our own keyboard and reflow checks.

| Check | Scope | Result |
| --- | --- | --- |
| axe, every page | 11 pages at 1280 px and 390 px wide | 0 violations ([results](accessibility-pages.json)) |
| axe, journeys | 164 states: quote, application with health questions, policy set-up, account changes and messages, claims (paid, careless, deliberate), cancelling and lapsing, How it's run (records, replays, the Agents view) | 0 violations |
| Reflow (1.4.10) | Every page at 320 px wide | No sideways scrolling ([results](accessibility-keyboard.json)) |
| Keyboard focus (2.4.7, 2.4.11) | Tabbing through every page at 320 px | Every stop shows a focus indicator and none is hidden behind other content |

## Fixed

1. **How it's run, Agents view:** the "Latest decisions / Sent to a person" buttons used `aria-selected`, which buttons don't support. They now use `aria-pressed`.
2. **Life insurance page:** the table of example prices was wider than the screen at 320 px. It now fits.
3. **How it's run:** long file links in the model cards, and the investments table, were wider than the screen at 320 px. They now wrap or scroll inside their box.

## Not proven by this check

Automated tools find about a third to a half of accessibility problems. Still to do: a person testing with a screen reader (VoiceOver on iPhone, NVDA on Windows), and reading-order and plain-English checks of the documents the site produces. Please report anything you find with the [Report a problem](https://github.com/DavidALADE/lifeinsurance/issues/new/choose) link in every page's footer.

## How to rerun

Serve `site/` locally, add axe-core to a page with Playwright, and run `axe.run` with the tags `wcag2a wcag2aa wcag21a wcag21aa wcag22aa`. The journey scripts used are the same ones as the section end-to-end checks.
