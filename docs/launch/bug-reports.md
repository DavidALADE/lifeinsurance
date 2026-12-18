# Launch check: a public bug report route (build plan section 11)

**Result: anyone can report a problem from any page.**

- Every page's footer has a **Report a problem** link to the [public issue tracker](https://github.com/DavidALADE/lifeinsurance/issues/new/choose). A short form asks where the problem is (a page or a public reference, never a policy number or passcode), what happened and what was expected, and what kind of problem it is (a price or decision, something an AI agent did, accessibility, How it's run, or something else).
- Security problems go privately, as described in [SECURITY.md](../../SECURITY.md). It says what counts, asks testers not to use real data or flood the service, and promises to publish each confirmed problem and its fix, as was done for the [red-team](red-team.md).
- **Operator action needed:** GitHub's private "Report a vulnerability" form is switched off for this repository. Until the repository owner switches it on, SECURITY.md tells reporters to ask for a private channel through an issue with no details.
