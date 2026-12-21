# HANDOFF.example.md

Three entries from a real log, shortened and with names, hashes and URLs removed.
Source: a private two-person web app built over about three weeks with Claude Code
(27 entries, 19 tasks, 51 commits). Newest entry goes first.

- [2026-12-12 11:40 IST, claude:exec, T03-T05] Done: pushed main to origin on the user's say-so.
  Verified: push succeeded. NOT verified: the live site still served the old build about
  7 minutes later (an icon returned 404). The host's dashboard needs the user's sign-in, so the
  cause (build queued, failed, or Git hook not firing) is unknown.
  Next: user checks the host's deployments for this commit, and redeploys or pastes the build error.
  Blockers: deploy status.

- [2026-12-12 11:15 IST, claude:exec, T02] Done: user confirmed the sign-in email now shows the code
  (the template had not been saved the first time; it must be saved on both the magic-link and the
  confirm-sign-up templates).
  Verified: by the user, on the live site.
  Not verified: typed-code login inside an installed iPhone Home Screen app.
  Decisions: T01 and T02 set to "in review"; only the user marks tasks done.
  Next: T03 settings screen, then T04 (turn off sign-ups once the partner has joined).
  Blockers: none.

- [2026-11-21 12:20 IST, claude:exec, tiny] Done: the session-start hook now matches
  `startup|resume|clear` (was `startup`), so a resumed session takes a fresh baseline and the
  owner's edits made between sessions are not counted as the agent's work.
  Verified: JSON parses; one-line diff.
  Decisions: no other handoff file touched.
  Next: none. Blockers: none.
