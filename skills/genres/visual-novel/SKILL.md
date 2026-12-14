---
name: visual-novel
description: >
  Visual novels and choice-driven stories in Unity: routes and endings, save-anywhere, backlog,
  skip-read-only, auto mode and typewriter text. Use for a VN or dating sim, loads at the wrong line,
  skip running through unread text or an unreachable ending. Not for dialogue in a larger game or the
  Ink and Yarn runtimes (`dialogue-systems`), or general menus (`game-ui-ux`).
---

# Visual novel

Owns the shape of a branching story and the reading conveniences players expect. The script
runtime (Ink, Yarn Spinner, Naninovel or your own graph) does the stepping; this skill decides routes, flags,
saves and the reader-facing systems, and checks them.

## When to use

- The game is mostly reading text with character art, backgrounds and choices.
- Planning routes and endings, affection systems, save behaviour, backlog, skip and auto, or
  checking that every ending can be reached.

**Not this skill:** NPC conversations inside another genre (`dialogue-systems`, with `rpg`
for quests); Ink or Yarn integration code (`dialogue-systems`); general menu layout
(`game-ui-ux`).

## Core workflow

1. **Find the runtime.** Naninovel (a paid asset) already has save-anywhere, rollback, backlog, skip,
   auto and text speed: restyle it and spend the effort on routes. With Ink or Yarn Spinner, build
   those systems from Pattern 1 and refs §4-5. For a pure VN with no other gameplay, say that Ren'Py
   exists and may be the cheaper tool, then follow the user's choice.
2. **Draw the route map** before writing: common route, the lock-in point (often about a
   third of the way through), each route's endings, and a true ending gated on finishing
   others if wanted. Write the flags and the thresholds each ending needs next to it.
3. **Size the script.** Readers average roughly 200-250 words per minute, so 1,000 words is
   about 4-5 minutes; a 2-hour VN is about 25,000-30,000 words. Give a meaningful choice or
   reaction every 5-15 minutes of reading, and make at least one later line visibly react to
   each important choice.
4. **Track state** as booleans for one-off decisions and counters for affection. For each
   route, add up the maximum affection the choices can give and set the ending threshold
   below it, with some slack for missed choices.
5. **Saves resume the exact line** with all flags, and seen-text data lives in a persistent
   store shared by all saves (refs §4).
6. **Check it.** Run what applies and report the output:
   - Ink: `inklecate -o story.json story.ink` (exit 1 on compile errors), then an EditMode test that
     walks the story breadth first: `Continue()` while `canContinue`, save `state.ToJson()` at each
     choice, then `LoadJson()` and `ChooseChoiceIndex(i)` for each branch, and collect `currentTags` at
     each end. Tag ending lines (`# ending: alice_good`) and assert that every planned ending appears.
     Cap the depth and skip states already seen;
   - custom graph: the same walk over `DialogueGraphRunner` from `dialogue-systems`;
   - in the game: save at a choice, quit, load, and confirm the same line and choices appear;
     enable skip on a fresh profile and confirm it stops at the first unseen line.

## Reader systems

| System | Default | Notes |
|--------|---------|-------|
| Text speed | fast by default, with a slider that ends at instant | store it in settings, not in the save |
| Skip | read text only; stops at choices and unseen lines | "skip all" is an option in settings |
| Auto-forward | delay scaled by line length; waits for the voice clip; pauses at choices | any input cancels it |
| Backlog | 100-200 lines, with voice replay | a recycled `ListView` or pooled rows, not one huge text |
| Saves | many slots with thumbnail, date and chapter, plus quick save | autosave at chapter starts and before choices |
| Galleries | CG, music and ending lists unlocked across all saves | profile file, next to the seen lines |

## Pattern 1: typewriter reveal that does not jump

```csharp
using System;
using System.Collections;
using System.Collections.Generic;
using TMPro;
using UnityEngine;

public class StoryBox : MonoBehaviour
{
    [SerializeField] private TMP_Text nameLabel, body;
    [SerializeField] private float charactersPerSecond = 60f;        // 0 = instant
    private readonly List<(string speaker, string text)> _backlog = new();
    private HashSet<string> _seen;                         // from the profile, shared by every save
    private bool _advance;

    public bool Skip { get; set; }                         // held key or toggle
    public bool Auto { get; set; }
    public IReadOnlyList<(string speaker, string text)> Backlog => _backlog;

    public void Init(HashSet<string> seenLines) => _seen = seenLines;
    public void PressAdvance() => _advance = true;         // from an input callback

    public IEnumerator ShowLine(string lineId, string speaker, string text)
    {
        bool read = _seen.Contains(lineId);
        if (!read) Skip = false;                           // skip stops at the first unread line
        nameLabel.text = speaker;
        body.text = text;                                  // wrapping is decided once, on the full text
        body.ForceMeshUpdate();
        int total = body.textInfo.characterCount;
        _advance = false;

        if (charactersPerSecond > 0f)
            for (float shown = 0f; shown < total && !_advance && !Skip; shown += charactersPerSecond * Time.unscaledDeltaTime)
            {
                body.maxVisibleCharacters = (int)shown;
                yield return null;
            }
        body.maxVisibleCharacters = int.MaxValue;          // the first press completes the line
        _backlog.Add((speaker, text));
        if (_backlog.Count > 200) _backlog.RemoveAt(0);
        _seen.Add(lineId);

        _advance = false;
        float wait = 1f + total * 0.04f;                   // auto mode: longer lines stay longer
        while (!_advance && !Skip && !(Auto && (wait -= Time.unscaledDeltaTime) <= 0f)) yield return null;
        if (Skip) yield return null;                       // one line per frame, never a frozen loop
    }
}
```

`maxVisibleCharacters` hides glyphs after layout, so lines never reflow and rich text tags never show.
In UI Toolkit, `Label` has no equivalent property: reveal with a rich text alpha tag, or use TextMeshPro
for the story box.

## Gotchas

- **Load resumes at the start of a scene** → only a checkpoint or node name is saved. Ink saves
  the exact position with `state.ToJson()`; Yarn Spinner restores only the node (refs §4).
- **Old saves break after an update** → lines moved or edited under a save. Give lines stable
  IDs, keep released labels, and test loading saves from the previous build.
- **Screenshot in the save slot shows the menu** → captured after the menu opened. Capture at the end of
  the frame before opening it, and scale it down to about 320x180.
- **Memory climbs through the story** → every background and CG is referenced by one scene. Load art by
  address per chapter and release it (`unity-addressables`).
- **Skip runs through new text** → seen-text stored per save, or skip set to "all". Store seen
  line IDs in persistent data shared by all saves.
- **An ending is unreachable** → thresholds above the maximum the choices can give, or a flag
  set on one branch and read on another. Run the reachability walk (step 6).
- **Choices feel fake** → branches merge back immediately with no reaction. Pay each choice
  off with at least one later line, sprite or option.
- **Text jumps between lines or shows raw tags** → the reveal slices the string (Pattern 1).
- **Branch explosion** → fully separate trees for every choice. Branch and merge, with flags
  that vary lines, and reserve full routes for the big decisions.
- **Text baked into code or images** → no translation path. Keep strings in the script or a
  table keyed by line ID, and leave room for 30% longer text in the box.

## References

- `references/script-and-flow.md`: read when designing the script data model, choosing a
  route structure, picking ending logic from flags, writing save-anywhere data (Ink and Yarn
  Spinner specifics), backlog, skip and auto behaviour, staging conventions or
  localisation.

## Related skills

- `dialogue-systems`: Ink and Yarn runtimes. `save-systems`: slots and versioning.
- `game-ui-ux`: text box, choices and backlog. `audio-design`: music and voice.
- `unity-addressables`: art and voice per chapter or language. `prototype-fast`: test the branch map in
  plain text first.

## Version notes

- Written for Unity 6.3 LTS with TextMeshPro (part of uGUI 2.0).
- inklecate exits 1 on compile errors; `-s` only prints story stats (no JSON, exit 0 even on
  errors) (inklecate/CommandLineTool.cs in https://github.com/inkle/ink, ink 1.2.1).
- Yarn Spinner for Unity 3.3.2 is the latest release (2026-11-17,
  https://github.com/YarnSpinnerTool/YarnSpinner-Unity/releases/tag/v3.3.2);
  `DialogueRunner.Dialogue.CurrentNode` (refs §4) still exists in it.
- Reading speed and words-per-hour figures are rough design estimates.
