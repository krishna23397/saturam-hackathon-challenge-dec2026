# Git workflow (agreed with the product owner)

Repo: https://github.com/krishna23397/saturam-hackathon-challenge-dec2026 (private), branch `main`, remote `origin`.

1. **Commit and tag only when every task of a challenge is complete** and its "Done when" checks passed, with the
   full regression green (173 baseline tests plus new ones). Do not compromise on quality to commit sooner.
2. One commit per completed challenge, in the existing style: `CH08: <what it adds, in plain words>`.
   Tag it `chNN` (and `chNN-final` only if a later fix is added). Never tag unfinished work.
3. Stage files **by name**, never `git add .` or `-A`.
4. **Never include `bursar/`**, `bursar_submission.zip`, `06-grant-disbursements/`, `*:Zone.Identifier` files,
   generated databases, `.env*` (except `.env.example`), `.venv/`, or anything from `/tmp`.
5. Push with `git push origin main --tags` only after rule 1 holds. The user signs in to GitHub; never ask for or handle credentials.
6. Before every commit show the staged file list and the test count, and mention anything unverified in the message body.
