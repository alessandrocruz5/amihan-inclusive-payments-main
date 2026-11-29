# 05: Split officer and borrower screens

**What to build:** Two screens instead of one combined page. The Loan officer's screen holds the Case queue, Case review, Case timeline, Loan file, policy search, Officer decision and metrics. A separate screen labelled "Borrower view (simulated)" shows the borrower message, document upload and chat for one Case. A project design system is set up before any UI work, and the existing low-contrast text is fixed. Spec: Implementation Decisions (Borrower view, Screens).

**Blocked by:** 03 (both change the same page; avoids merge conflicts)

**Status:** ready-for-agent

- [ ] A project `DESIGN.md` exists and both screens follow it
- [ ] The officer screen can open any Case and move to its Borrower view; the Borrower view can return to the officer screen
- [ ] The Borrower view is clearly labelled simulated and shows no officer-only content (flags, officer clauses, decision controls)
- [ ] Everything the current page can do is still reachable from one of the two screens
- [ ] Text meets WCAG AA contrast; the impeccable low-contrast finding is gone
- [ ] Pages stay light for weak connections (no external scripts or fonts beyond the design system's allowance)
