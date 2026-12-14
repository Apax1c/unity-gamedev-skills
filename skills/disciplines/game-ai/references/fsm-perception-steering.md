# State machine, perception and steering

Contents:
1. State machine with queued transitions and shared exits
2. Sight and hearing sensor
3. Priority-truncated steering

## 1. State machine with queued transitions and shared exits

The machine owns every transition, so the first state's `Enter` runs like every other. A request made
during `Enter`, `Exit` or `Tick` is queued and applied afterwards. Shared exits (death, stun) live in
one place. States are created once per agent and reused, so changing state allocates nothing.

```csharp
using System;
using UnityEngine;

public abstract class AiState
{
    public virtual void Enter() { }
    public virtual void Tick(float dt) { }
    public virtual void Exit() { }
}

public sealed class AiStateMachine
{
    private readonly Func<AiState> _sharedExit;         // returns Dead or Stunned, or null
    private AiState _queued;

    public AiState Current { get; private set; }
    public float TimeInState { get; private set; }
    public event Action<AiState, AiState> Changed;      // log it, draw it

    public AiStateMachine(Func<AiState> sharedExit) => _sharedExit = sharedExit;

    public void Request(AiState next) => _queued = next;          // the last request in a tick wins

    public void Tick(float dt)
    {
        TimeInState += dt;
        AiState shared = _sharedExit?.Invoke();         // checked first, so no state can forget it
        if (shared != null && shared != Current) Request(shared);
        else if (_queued == null) Current?.Tick(dt);

        for (int hops = 0; _queued != null; hops++)     // Enter may queue again
        {
            if (hops > 8) throw new InvalidOperationException("States keep requesting each other in Enter.");
            (AiState next, AiState previous) = (_queued, Current);
            _queued = null;
            previous?.Exit();
            Current = next;
            TimeInState = 0f;
            Changed?.Invoke(previous, next);
            next.Enter();
        }
    }
}

// A guard that patrols, chases the last known position, then searches.
public sealed class GuardBrain
{
    public const float ChaseRange = 10f, GiveUpRange = 14f, MinTime = 0.4f;     // hysteresis
    public readonly AiStateMachine Machine;
    public readonly AiState Patrol, Chase, Search, Dead;

    public GuardBrain(Transform self, Senses senses, Action<Vector3> goTo, Func<bool> isDead, Func<Vector3> nextPatrolPoint)
    {
        Machine = new AiStateMachine(() => isDead() ? Dead : null);
        Patrol = new PatrolState(this, self, senses, goTo, nextPatrolPoint);
        Chase = new ChaseState(this, self, senses, goTo);
        Search = new SearchState(this, senses);
        Dead = new DeadState();
        Machine.Request(Patrol);
    }

    private sealed class PatrolState : AiState
    {
        private readonly GuardBrain _b; private readonly Transform _self; private readonly Senses _s;
        private readonly Action<Vector3> _goTo; private readonly Func<Vector3> _next;
        private Vector3 _point;
        public PatrolState(GuardBrain b, Transform self, Senses s, Action<Vector3> goTo, Func<Vector3> next)
        { _b = b; _self = self; _s = s; _goTo = goTo; _next = next; }

        public override void Enter() => _goTo(_point = _next());
        public override void Tick(float dt)
        {
            if (_s.CanSee && Vector3.Distance(_self.position, _s.LastKnownPosition) < ChaseRange)
                _b.Machine.Request(_b.Chase);
            else if (Vector3.Distance(_self.position, _point) < 1f) _goTo(_point = _next());
        }
    }

    private sealed class ChaseState : AiState
    {
        private readonly GuardBrain _b; private readonly Transform _self; private readonly Senses _s;
        private readonly Action<Vector3> _goTo;
        public ChaseState(GuardBrain b, Transform self, Senses s, Action<Vector3> goTo)
        { _b = b; _self = self; _s = s; _goTo = goTo; }

        public override void Tick(float dt)
        {
            _goTo(_s.LastKnownPosition);                // never the live position without sight
            if (_b.Machine.TimeInState < MinTime) return;
            float distance = Vector3.Distance(_self.position, _s.LastKnownPosition);
            if (distance > GiveUpRange) _b.Machine.Request(_b.Patrol);
            else if (!_s.CanSee && distance < 1f) _b.Machine.Request(_b.Search);
        }
    }

    private sealed class SearchState : AiState
    {
        private readonly GuardBrain _b; private readonly Senses _s;
        public SearchState(GuardBrain b, Senses s) { _b = b; _s = s; }
        public override void Tick(float dt)             // look around: play the animation in Enter
        {
            if (_s.CanSee) _b.Machine.Request(_b.Chase);
            else if (_b.Machine.TimeInState > 4f) _b.Machine.Request(_b.Patrol);
        }
    }

    private sealed class DeadState : AiState { }
}
```

`1f` as the arrival distance must be larger than the agent's `stoppingDistance`, or the state never
ends.

## 2. Sight and hearing sensor

One sensor per agent, on a timer, with a random phase so agents do not all cast on one frame. Tests run
from cheap to expensive.

```csharp
using System;
using UnityEngine;

public class Senses : MonoBehaviour
{
    [SerializeField] private Transform eye;
    [SerializeField] private float sightRange = 20f;
    [SerializeField, Range(0f, 180f)] private float halfAngle = 55f;
    [SerializeField] private float interval = 0.15f;
    [SerializeField] private LayerMask blockers;         // walls only: neither agents nor the player
    [SerializeField] private float[] aimHeights = { 1.6f, 1.0f };      // head, chest
    private Transform _target;
    private float _timer;

    public bool CanSee { get; private set; }
    public Vector3 LastKnownPosition { get; private set; }
    public float Awareness { get; private set; }         // 0..1; act at 1 so the player can react

    private static event Action<Vector3, float> Noise;
    public static void MakeNoise(Vector3 at, float radius) => Noise?.Invoke(at, radius);

    // Static events survive Play Mode when domain reload is off.
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
    private static void ResetStatics() => Noise = null;

    public void SetTarget(Transform target) => _target = target;

    private void OnEnable() { Noise += Hear; _timer = UnityEngine.Random.value * interval; }
    private void OnDisable() => Noise -= Hear;

    private void Update()
    {
        _timer -= Time.deltaTime;
        if (_timer > 0f) return;
        _timer += interval;

        bool visible = _target != null && IsVisible(_target.position);
        if (visible)
        {
            LastKnownPosition = _target.position;
            float near = 1f - (_target.position - eye.position).magnitude / sightRange;
            Awareness = Mathf.Min(1f, Awareness + interval * Mathf.Lerp(1f, 5f, near));
        }
        else Awareness = Mathf.Max(0f, Awareness - interval * 0.5f);
        CanSee = visible && Awareness >= 1f;
    }

    private bool IsVisible(Vector3 feet)
    {
        Vector3 to = feet + Vector3.up * aimHeights[0] - eye.position;
        if (to.sqrMagnitude > sightRange * sightRange) return false;
        if (Vector3.Angle(eye.forward, to) > halfAngle) return false;
        foreach (float height in aimHeights)             // any clear line counts
            if (!Physics.Linecast(eye.position, feet + Vector3.up * height, blockers, QueryTriggerInteraction.Ignore))
                return true;
        return false;
    }

    private void Hear(Vector3 at, float radius)
    {
        if ((at - transform.position).sqrMagnitude <= radius * radius && !CanSee) LastKnownPosition = at;
    }
}
```

In 2D use `Physics2D.Linecast` and `transform.right` (or the facing sign) as the forward direction. For
hundreds of agents, batch the lines with `RaycastCommand`.

## 3. Priority-truncated steering

Blending behaviors with weights lets opposing forces cancel. Spend a fixed budget in order instead:
avoidance first, then separation, then path following.

```csharp
using UnityEngine;

public static class Steering
{
    // `wants` is ordered from most to least important. Integrate: velocity += result * dt.
    public static Vector3 Prioritize(System.ReadOnlySpan<Vector3> wants, float maxForce)
    {
        Vector3 total = Vector3.zero;
        float budget = maxForce;
        foreach (Vector3 want in wants)
        {
            Vector3 f = Vector3.ClampMagnitude(want, budget);
            total += f;
            budget -= f.magnitude;
            if (budget <= 0.001f) break;
        }
        return total;
    }

    public static Vector3 Arrive(Vector3 position, Vector3 velocity, Vector3 target, float maxSpeed, float slowRadius)
    {
        Vector3 offset = target - position;
        float distance = offset.magnitude;
        if (distance < 0.001f) return -velocity;
        float speed = maxSpeed * Mathf.Min(distance / slowRadius, 1f);
        return offset / distance * speed - velocity;
    }
}
```

Call it with `stackalloc`, which allocates nothing:
`Steering.Prioritize(stackalloc Vector3[] { avoid, separate, arrive }, maxForce)`.
