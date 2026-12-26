# Orchestrating larger tasks

Contents:
1. Size the task
2. The project map first
3. The plan the user sees
4. Running the steps
5. Model and effort per call
6. Unity rules for agents
7. When something fails
8. The final report

The main session is the director: it talks to the user, plans, starts agents and checks their results.
Agents never start other agents. Agent names below are the pack's: in Claude Code they appear as
`unity-gamedev:<name>` (or `unity-gamedev-core:<name>`). Use whichever the session lists; if an agent is
missing, do that step here and say so.

## 1. Size the task

| Size | Looks like | Do |
|---|---|---|
| Small | a bug, one script, a tweak, a question | work here with the routed skills. No agents, no plan |
| Medium | one system or feature in code that exists ("add a dash", "save settings") | write the code here; then `unity-reviewer`; then `unity-docs-keeper` if the project has docs |
| Large | a new mechanic, several systems, a new enemy type with AI, UI and audio, a refactor across assemblies | the full cycle below |

When unsure between two sizes, pick the smaller one. Agents start without this conversation and re-read
the project: for small work they cost more than they save. The user can always ask for the full cycle,
and an explicit "plan it", "use agents" or "full pipeline" means Large.

## 2. The project map first

For Medium and Large work, check `.claude/unity-project-map.md`:

- missing → for Large, start `unity-project-mapper` before planning; for Medium, offer it in one line and
  go on without it;
- present → run the map skill's checker on it (`--no-package-cache` is enough here). `map-behind` or
  errors → start `unity-project-mapper` to update it before planning Large work.

Pass the map's path to every agent. The map wins over generic advice, including this pack's.
If the project has its own role skills or agents (an architect, a reviewer), prefer them for that role,
or pass their file to the pack's agent as context.

## 3. The plan the user sees

Show this, then wait for a yes. After the yes, run to the end without stopping, unless a step fails in a
way that changes the plan (section 7).

```
Task: <one line>        Size: Large        Map: <found, checked | updated | missing>
Ponytail: step 3 lite, step 4 full        (only if it is installed; only steps that write code)
1. Design         unity-designer       sonnet/medium   skills: platformer, game-feel
2. Explore        Explore              haiku/low       find: current dash, input actions   (with 1)
3. Implement A    unity-implementer    <session>/high  skills: unity-physics   files: Player/*
4. Implement B    unity-implementer    <session>/medium skills: game-ui-ux     files: UI/DashMeter*
5. Review         unity-reviewer       <session>/medium the diff of 3-4
6. Docs           unity-docs-keeper    sonnet/low      design + technical
Checks: compile, EditMode tests, PlayMode test DashTests
Cost: 6 agents; each re-reads the project.
```

Split implementation into steps by system or assembly, each with its own files, in the order they depend
on each other. Two or three steps is normal; more than five means the task should be split with the user.

## 4. Running the steps

- **In parallel** only what writes nothing in the Unity project: `Explore` and `unity-designer`, or a few
  `Explore` searches. Start them in one message.
- **One at a time** for everything that writes: each `unity-implementer`, then the review, then the docs.
- Every brief is self-contained: the goal, the design (paste the designer's result, do not summarize it
  away), the files to touch, the map's path, the skills to load (from the routing tables), what done looks
  like, and what not to touch. An agent has none of this conversation.
- If ponytail is installed, the brief of each `unity-implementer` has a line with the level from the router's
  table: `Ponytail: lite. Load the skill ponytail:ponytail with this level before you write code.` Briefs for
  design, search, review, the map and docs do not mention it. The plan itself is made without ponytail: size,
  agents and checks come from this file.
- After each implementer, read its report and look at the diff yourself before the next step. Compile
  errors are fixed before going on.
- Review: give the reviewer the brief, the design and the diff range. Return CRITICAL and MAJOR findings
  to a `unity-implementer` with the reviewer's text; then review again. At most two rounds; after that,
  report what is still open.
- Docs last, with the final diff.

## 5. Model and effort per call

The agents' own settings are defaults. Choose for each call by the difficulty of that step, not by the
role, and show the choice in the plan. Pass `model` and `effort` on the Agent call.

| The step is | Model | Effort |
|---|---|---|
| mechanical: search, rename, a docs update for a small diff, a map refresh | `haiku` or `sonnet` | low |
| typical: a normal feature step, a design of a simple mechanic, a review of a small diff | the session's model (`inherit`) | medium |
| hard: architecture across systems, networking, concurrency or save migration, a bug nobody has explained, a review of a large or risky diff | the session's model | high |

Never give an agent a stronger model than the session's unless the user asked. `xhigh` and `max` only
when the user asks.

## 6. Unity rules for agents

- Two agents never write in one Unity project at the same time: Unity compiles all scripts together, so
  one agent's half-done file breaks the other's compile.
- No worktree isolation for implementers: a second copy needs its own `Library/` and a full import.
- `Temp/UnityLockfile` means the Editor is open. Batch mode will fail; never close the user's Editor. Use an
  Editor connection if the session has one; otherwise agents skip compiling and the report says so.
- Scenes, prefabs and assets are not edited as text while the Editor is open.
- Package installs, Project Settings changes and deletions need the user's yes, even inside an approved
  plan, unless the plan named them.

## 7. When something fails

- An agent reports it could not finish: read why. Fix small gaps here; re-brief once with what was
  missing; then stop and ask the user.
- The design or the code shows the plan was wrong (a system works differently than assumed): stop, show
  the user what changed and a new plan.
- The review keeps finding the same CRITICAL problem after two rounds: stop and report.

## 8. The final report

In this order, short:
- what now works, in the user's words;
- files changed (grouped by step);
- checks: compiled or not, tests run and their results, review verdict and open findings;
- docs updated;
- what was not done or not verified, plainly.
Nothing is committed unless the user asked.
