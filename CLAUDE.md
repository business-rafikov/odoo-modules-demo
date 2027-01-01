# Task: An Odoo module with an AI agent that reads a supplier invoice, drafts the bill, flags anomalies and waits for a person to approve it. Use the free Community edition.

# Implementation details

- Check in advance whether Community edition supports all necessary features.
- Check in advance whether such module has real use for businesses. Maybe Odoo has something builtin already?
- Before starting anything provide a detailed implementation plan.
- Use public official standards for all used technologies (Python, Javascript, XML, PostgreSQL, internal Odoo standards etc).
- Build rich documentation in "/claude" folder.
- Generate business-oriented README.md in the root with full index of documentation in "/claude".
- Use the most recent stable version of Odoo (20.0 as of January 2027).
- Save all instructions given by the user in chat to this file.
- Generate a proprietary license for the code.
- Include in README.md a warning that the module was never tested in real life and that no AI testing was performed.
- Preconfigure the basic Haiku model by default, for testing.
- The connector for AI models must allow switching between external paid models and local models.
- Test with the real Haiku model in this project, but only as the final step, after the user's final approval of all initial development steps. Until then, do not call real AI.
- Perform all work in the main branch, in multiple commits. Do not create separate branches.
- Create three modules: AI connector, main bill module, purchase order add-on. Write our own AI connector.
- An approver may override serious (blocking) anomalies, with a written reason.
- The user will rename the repository and the environment first. Wait for that and for the user's final approval before starting the implementation.
- Record everything agreed with the user in the repository. Current state: `claude/03-decisions-and-status.md`.
