# Decisions: way of working

| Decision | Source |
|---|---|
| All work directly in `main`, in multiple commits. No separate branches, and so no pull requests. Confirmed again on 2027-01-01, after the session tooling had created a branch | owner |
| A detailed plan first; implementation only after the owner's approval. Approval given on 2027-01-01 ("Start implementation of the project") | owner |
| Nothing runs on GitHub. All tests and checks run on the development machine before a push. Only exception since 2027-01-01: the [test with real AI](../dev/testing.md#phase-8-test-with-real-ai), started by hand | owner |
| Legal, quality and security checks are repeated in [rounds](../dev/testing.md#legal-quality-and-security-checks) until one finds nothing | owner |
| Every instruction given in chat is saved in `CLAUDE.md` | owner |
| Everything agreed is recorded in `claude/decisions/`, rich documentation in `claude/` | owner |
| Documentation in standard folders: `claude/main/` for all main parts, `claude/dev/` for development, `claude/decisions/`. No numeric prefixes in file names | owner |
| Every fact stands in a single place, and other pages link to it. Exceptions: `README.md` is a summary for business readers, warnings are repeated where they matter, and decisions say what was agreed and why | owner for the rule, developer for the exceptions |
| Diagrams are images, not text | owner. SVG was chosen by the developer: sharp at every size, and its text can be edited |
