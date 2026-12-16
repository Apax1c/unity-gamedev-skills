---
name: game-ai
description: >
  Enemy and NPC AI architecture in Unity C#: choosing state machine, behavior tree or utility, plus
  perception, steering and grid A*. Use for patrol and chase, finding a path on a grid, agents stuck on
  corners, or enemies that see through walls. Not for behavior tree or utility code
  (`ai-behavior-trees-utility-ai`) or NavMesh baking and NavMeshAgent setup (`unity-navmesh`).
---

# Game AI architecture

Split every agent into layers that pass one small value to the next: **perceive** (facts) →
**decide** (an intent such as "go to X", "attack Y") → **path** (waypoints) → **steer** (a velocity) →
**animate**. Most bad AI is a layer doing another layer's job: a state that raycasts, a pathfinder
called every frame, steering that ignores the path.

## When to use

- Choose a decision model, or fix one that has grown into flag soup.
- Build or debug a state machine, perception, steering, A* on a grid or graph, or a flow field.
- Diagnose agents that get stuck, oscillate, react unfairly fast or see through walls.

**Not this skill:** behavior tree and utility runtimes go to `ai-behavior-trees-utility-ai`;
`NavMeshSurface`, `NavMeshAgent` and links go to `unity-navmesh`; movement feel goes to `physics-tuning`.

## Pick the decision model

| Situation | Default |
|---|---|
| 2-6 states with obvious transitions (door, turret, simple guard) | State machine |
| Several states share exits (stunned, dead) | State machine with shared exits checked first |
| Many prioritized, interruptible behaviors reused across enemy types | Behavior tree |
| Graded trade-offs (which target, heal or attack, needs) | Utility scoring, usually inside a tree branch |
| Multi-step plans with preconditions that should emerge | GOAP, only if a tree cannot express it |

A common shipping mix is a state machine for the top mode (Idle, Combat, Dead) with a tree inside
Combat. Start with the state machine and promote a state when its transitions stop fitting on one
screen. Do not use an Animator Controller as the AI brain: transitions hide in the asset, cannot be
unit-tested and merge badly.

## Core workflow

1. **Read the project first:** existing AI code, navigation (NavMesh, Tilemap, A* Pathfinding Project),
   and how enemies find the player today. Extend what exists.
2. **Write perception once.** One sensor per agent writes `CanSee`, `LastKnownPosition` and `HeardAt`
   on a timer (5-10 Hz). Decisions read those facts and never raycast.
3. **Pick the model** and keep transitions inside states, not in scattered `if (state == ...)` checks.
4. **Path on the coarsest graph that works.** 3D worlds and most 2D ones: NavMesh. Tile games: A* on the
   grid. Cache the path and follow the next waypoint.
5. **Put tuning in a ScriptableObject per enemy type** (ranges, reaction time, speeds), so designers
   tune without prefab edits.
6. **Add stuck and fairness guards** (see Gotchas) before tuning numbers.
7. **Run the checks** below, then watch with gizmos for the path, the state and the sight cone.

## Patterns

### 1. NavMeshAgent as path planner only

When steering or root motion moves the body, let the agent plan and nothing else.

```csharp
using UnityEngine;
using UnityEngine.AI;

[RequireComponent(typeof(NavMeshAgent), typeof(CharacterController))]
public class AgentMover : MonoBehaviour
{
    [SerializeField] private float repathDistance = 1f;
    private NavMeshAgent _agent;
    private CharacterController _body;
    private Vector3 _goal;

    private void Awake()
    {
        _agent = GetComponent<NavMeshAgent>();
        _body = GetComponent<CharacterController>();
        _agent.updatePosition = false;                  // two systems moving one body causes jitter
    }

    public void GoTo(Vector3 goal)                      // safe to call every decision tick
    {
        if (_agent.hasPath && (goal - _goal).sqrMagnitude < repathDistance * repathDistance) return;
        _goal = goal;
        _agent.SetDestination(goal);
    }

    private void Update()
    {
        _body.SimpleMove(_agent.desiredVelocity);
        _agent.nextPosition = transform.position;       // keep the simulated agent on the body
    }
}
```

### 2. Stuck detection

```csharp
using UnityEngine;

public sealed class StuckDetector
{
    private readonly float _window, _minProgress;
    private float _timer, _best = float.MaxValue;
    public StuckDetector(float window = 2f, float minProgress = 0.5f) { _window = window; _minProgress = minProgress; }

    public void Reset() { _timer = 0f; _best = float.MaxValue; }        // call on every new goal

    // remaining = distance left along the path. True means: repath, or give up after two tries.
    public bool Tick(float remaining, float dt)
    {
        if (remaining < _best - _minProgress) { _best = remaining; _timer = 0f; return false; }
        _timer += dt;
        if (_timer < _window) return false;
        Reset();
        return true;
    }
}
```

## Check it

- **A\* admissibility:** on 50 random grids the A* cost equals the Dijkstra cost. The test is in
  `references/pathfinding.md`.
- **State flicker:** log transitions with `Time.time` in a scripted PlayMode run. More than about two
  per second for one agent means missing hysteresis.
- **Stuck:** run agents through the level at a higher `Time.timeScale` and fail when a
  `StuckDetector` fires.
- **On screen:** `OnDrawGizmosSelected` for the path, sight cone and last known position;
  `Handles.Label` for the current state.

## Gotchas

**State machine**
- **The first state's `Enter` never runs** when the machine assigns it directly. Route it through the
  same transition method as every other state.
- **Changing state inside `Enter` or `Exit`** re-enters the machine. Queue the next state and apply it
  after the update.
- **Threshold flicker.** Chase at 10 m and give up at 10 m toggles every frame. Give up at 14, and add
  a minimum time in state of 0.3-0.5 s.

**Perception**
- **Check cheap to expensive:** squared distance, view cone, then one linecast. Stagger agents.
- **A ray to the target's pivot** hits the floor (pivot at the feet). Aim at the chest and head.
- **The ray hits the agent's own collider,** or a trigger. Use a layer mask without the agent's layer
  and `QueryTriggerInteraction.Ignore`.
- **Omniscient AI feels like cheating.** Chase the last known position, then search. Delay the first
  reaction by 0.2-0.5 s, or fill an awareness meter faster at close range.

**Steering**
- **Weighted sums cancel:** seek plus avoid can add up to zero at a wall. Spend a force budget in
  priority order instead.
- **Waypoint radius smaller than one step** (`speed * deltaTime`) makes agents orbit the point.
- **Separation over every pair** is O(n²). Use a spatial hash, or `Physics.OverlapSphereNonAlloc` with a
  small mask.

**Pathfinding**
- **Reading the path on the same frame.** `SetDestination` is asynchronous: check `pathPending` before
  `remainingDistance`, which is 0 until the path is ready.
- **Partial paths.** `pathStatus` is `PathPartial` when the goal is unreachable; the agent walks to the
  nearest point and stands there. Handle it.
- **Diagonal corner cutting:** allow a diagonal step only when both orthogonal neighbours are open.
- **Unreachable goal floods the whole grid.** Label connected regions once and reject cross-region
  requests, or cap the search.
- **Repathing every frame.** Repath when the target moved about 1 m, or every 0.25-0.5 s, staggered.
  Many agents with one goal: one flow field.

## References

- `references/pathfinding.md`: read when writing A* for a grid or Tilemap, choosing a heuristic,
  testing it, or building a flow field.
- `references/fsm-perception-steering.md`: read when implementing the state machine, a sight and
  hearing sensor, or priority steering.

## Related skills

- `ai-behavior-trees-utility-ai`: the runtime once that model is chosen.
- `unity-navmesh`: baking, agents, links. Unity's official plugin has `initialize-ai-navigation`.
- `unity-scriptableobjects`: enemy tuning data; `unity-animation`: driving the Animator from velocity.
- `performance-optimization`: hundreds of agents; `procedural-gen`: the graph the AI walks.

## Version notes

The C# needs no packages; the NavMesh parts use `UnityEngine.AI`, the same in Unity 2022 and Unity 6.
