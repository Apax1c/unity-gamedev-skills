---
name: prototype-fast
description: >
  Builds a throwaway playable Unity prototype in about an hour to answer one question, usually "is this
  mechanic fun?": a one-question brief, a greybox, a debug HUD, a playtest and a keep, kill or
  retune call. Use for "prototype this", "just get something playable" or whether to keep
  prototype code. Not for a timed jam (`game-jam`) or level blockouts (`level-design`).
---

# Prototype Fast

Get a mechanic playable fast to learn whether it is worth building. The output is a
**decision** (keep, kill or retune) written down in the repo, not a product. The agent writes
the brief, builds the smallest thing that answers it, instruments it, and asks the user to play;
the user's report decides.

## When to use

- Validating one mechanic or "what if", a quick slice of one interaction, or de-risking an idea
  before committing real time.

**Not for:** a jam with a deadline and submission (`game-jam`); level layout and blockout
(`level-design`); shipping (`steam-publish`, `itch-publish`); the production build of a
validated feature (`unity-*` or genre skill).

## Workflow

1. **Write the brief first** to `BRIEF.md` in the prototype folder (Pattern 1) and confirm it with the
   user: one question, the core verb, keep and kill signals, a timebox. Two questions means two
   prototypes; one that tests everything decides nothing.
2. **Default to throwaway.** Hard-code values, one file is fine, no architecture. Choose "keep"
   structure only when the user says the code will grow, because prototypes that pretend to be
   production code rot into the shipping codebase.
3. **Contain it.** In an existing project use `Assets/_Prototypes/<Idea>/` with its own scene and its
   own assembly definition, so game code cannot reference it by accident. `BRIEF.md` lives in that
   folder too. Keep the scene out of the build scene list. Otherwise use a separate project or a
   throwaway branch.
4. **Greybox everything but the verb.** `GameObject.CreatePrimitive`, default materials, `OnGUI` text,
   no audio or one debug beep. Spend nothing on what the question does not depend on.
5. **Instrument the question.** Draw a debug HUD with the values being judged (speed, jump
   height, timing window, time to first success) and expose the tuning values as
   `[SerializeField]` fields with `[Range]`, so they can be changed while playing. Play Mode changes are
   lost on stop: copy the component values before stopping, or keep them in one ScriptableObject.
6. **Run it yourself first** (Verify), then **ask the user to play** without explanation and
   report: did they do the core verb unprompted, how long it took, did they replay, what felt
   off. If someone else can play, ask the user to watch them and report the same.
7. **Make the call against the brief** and append it to `BRIEF.md`: keep (schedule a rewrite in
   the real project), kill (one line on what was learned), or retune (change one constant and
   play again).

## Patterns

### 1. `BRIEF.md`

```text
QUESTION:   The one thing this must prove, ideally yes/no.
CORE VERB:  The single action the player repeats.
THROWAWAY:  yes (default) | no, because ...
TIMEBOX:    e.g. 60 min; stop when it ends, even if unfinished.
KEEP IF:    observable signal (see Pattern 3).
KILL IF:    observable signal.
RESULT:     <date> keep | kill | retune - evidence from the playtest
```

### 2. Only the verb is real

```csharp
using UnityEngine;
using UnityEngine.InputSystem;

[RequireComponent(typeof(CharacterController))]
public class DashPrototype : MonoBehaviour                 // one file, drop it on a capsule, press Play
{
    [SerializeField, Range(1f, 20f)] private float runSpeed = 8f;
    [SerializeField, Range(5f, 60f)] private float dashSpeed = 30f;
    [SerializeField, Range(0.05f, 0.5f)] private float dashTime = 0.15f;
    private CharacterController _body;
    private Vector3 _dash;
    private float _dashLeft, _firstDashAt = -1f;
    private int _dashes;

    private void Awake() => _body = GetComponent<CharacterController>();

    private void Update()
    {
        Keyboard k = Keyboard.current;                     // direct device reads are fine in a prototype
        if (k == null) return;
        var move = new Vector3(k.dKey.value - k.aKey.value, 0f, k.wKey.value - k.sKey.value).normalized;
        if (k.spaceKey.wasPressedThisFrame && move != Vector3.zero)
        {
            (_dash, _dashLeft) = (move, dashTime);
            if (_dashes++ == 0) _firstDashAt = Time.timeSinceLevelLoad;
        }
        _dashLeft -= Time.deltaTime;
        _body.Move((_dashLeft > 0f ? _dash * dashSpeed : move * runSpeed) * Time.deltaTime);
    }

    private void OnGUI() =>                                // the values the brief judges
        GUI.Label(new Rect(10, 10, 500, 30), $"speed {_body.velocity.magnitude:0.0}  dashes {_dashes}  first at {_firstDashAt:0.0}s");
}
```

### 3. Keep, kill or retune

```text
KEEP when, with placeholder art:
  - a fresh player does the core verb on purpose within about 30 s, unprompted, and
  - they replay the loop without being asked.
KILL when:
  - the verb only feels good after it is explained, or
  - making it fun needs systems far beyond the prototype, or
  - art or levels are being added to avoid admitting the verb is flat.
RETUNE when one value is clearly off (too slow, window too tight): change it, play again.
```

## Verify

Run these yourself before handing the prototype to the user:

1. The project compiles and the scene enters Play Mode with no errors in the Console.
2. The loop completes: start, perform the verb, succeed or fail, restart. Drive it with a
   PlayMode test and `InputTestFixture` (`unity-input-system`) if that takes minutes; otherwise play it
   once.
3. The debug HUD shows the values named in the brief and they change as expected.
4. `git status` (or a search for imports) shows nothing outside the prototype folder
   changed: no packages, project settings, tags or layers that the game now depends on.
5. `BRIEF.md` has a RESULT line after the user's playtest.

## Gotchas

- **Polishing too early.** Art, menus and audio make a flat verb look finished and delay the
  verdict.
- **No kill criteria.** Without a written "kill if", every prototype "has potential" and nothing
  is cut. Decide the signal before anyone is attached to the code.
- **Building systems instead of the mechanic.** Inventory, saves and settings are not the
  question. Stub them.
- **The spike becomes the product.** A keep authorizes a rewrite in the real project, not a
  copy-paste of prototype code and its assumptions.
- **Prototyping inside the real codebase.** It tangles experiments with shipping systems and
  makes the spike expensive to delete.
- **Only the author playtests.** The author knows the controls and the intent. One uncoached
  player reveals more in two minutes than an hour of self-play, so always ask the user for a
  report rather than judging it yourself.

## Related skills

- `game-jam`: the same scope discipline under a deadline with a submission.
- `level-design`: when the question is about a level's layout rather than a mechanic.
- `game-feel`: juice, only after the verb is proven.
- `unity-csharp-scripting`, `unity-input-system` and the genre skills: for the greybox itself and for the
  rewrite after a keep.
