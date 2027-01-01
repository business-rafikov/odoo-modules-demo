# Decisions: way of working

| Decision | Source |
|---|---|
| All work directly in `main`, in multiple commits. No separate branches, and so no pull requests. Confirmed again on 2027-01-01, after the session tooling had created a branch | owner |
| A detailed plan first; implementation only after the owner's approval. Approval given on 2027-01-01 ("Start implementation of the project") | owner |
| Phases 1-7 need the owner's approval before phase 8, the test with real AI | owner |
| No tests with real payments, and the documentation highlights this | owner |
| Every instruction given in chat is saved in `CLAUDE.md` | owner |
| Everything agreed is recorded in `claude/decisions/`, rich documentation in `claude/` | owner |
| Documentation in standard folders: `claude/main/` for all main parts, `claude/dev/` for development, `claude/decisions/`. No numeric prefixes in file names | owner |
