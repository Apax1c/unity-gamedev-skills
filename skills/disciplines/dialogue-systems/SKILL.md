---
name: dialogue-systems
description: >
  Branching dialogue in Unity with Ink, Yarn Spinner or a small JSON graph runner in C#: lines,
  choices, conditions, variables, localization IDs and validation. Use for NPC conversations, barks,
  .ink or .yarn files, or a dialogue that dead-ends. Not for visual-novel backlog and skip
  (`visual-novel`), quests (`rpg`) or text box layout (`game-ui-ux`).
---

# Dialogue systems

Model a conversation as a graph: nodes hold lines, choices branch, conditions gate options and a
variable store remembers what the player did. Decide first whether to adopt or build: Ink or Yarn
Spinner when writers need real flow control, a small data-driven runner when lines, choices and flags
are enough. Never invent a scripting language.

## When to use

- Branching conversations, choice menus, or narrative state that later lines read.
- Choosing between Ink, Yarn Spinner, a node-editor asset and a custom graph.
- Wiring a dialogue runtime into the game loop: advance, show choices, run commands, persist.

**Not this skill:** visual-novel presentation (`visual-novel`), quest logic (`rpg`), text box and
choice layout (`game-ui-ux`), saving variables (`save-systems`).

## Core workflow

1. **Inspect the project.** Look for `.ink`, `.yarn`, `.yarnproject`, packages such as
   `com.inkle.ink-unity-integration` or `dev.yarnspinner.unity`, a paid asset (Pixel Crushers Dialogue
   System, Articy), or the team's own JSON. Keep what exists.
2. **Choose the tool.**
   - **Ink:** prose first, weave and gather flow, read counts as free flags. Best for text-heavy
     stories.
   - **Yarn Spinner:** nodes, explicit `<<commands>>` dispatched to C#, line IDs and Unity
     Localization support built in. Best for game-driven dialogue.
   - **Custom runner:** a JSON graph and about 150 lines of C#, when you need full control or no
     dependency. Full code in `references/runner.md`.
3. **Define the contract.** A node yields a line (speaker and line ID), a set of choices, a command, or
   an end. The runner hands these to the UI and waits; the UI never reads the graph.
4. **Keep variables in one store** outside the UI, so cutscenes, tests and saves see the same state.
5. **Author line IDs from day one.** Display text comes from a String Table (`com.unity.localization`;
   Unity's official plugin has a `localization` skill).
6. **Apply costs on the choice**, not on a node the player can revisit.
7. **Validate before handing back** (see "Check it").

## Patterns

### 1. Dialogue graph (data, not code)

```json
{
  "start": "guard_intro",
  "vars": { "gold": 0, "gate_open": false },
  "nodes": {
    "guard_intro": {
      "speaker": "Guard", "line": "DLG_GUARD_001",
      "choices": [
        { "text": "DLG_OPT_BRIBE", "to": "bribe", "if": "gold >= 50", "set": { "gold": "gold - 50" } },
        { "text": "DLG_OPT_LEAVE", "to": "end" }
      ]
    },
    "bribe": { "speaker": "Guard", "line": "DLG_GUARD_BRIBED", "set": { "gate_open": true }, "next": "end" },
    "end": { "end": true }
  }
}
```

`line` and `text` are string-table keys. `if` gates a choice, `set` writes variables. The gold cost
sits on the choice, so it is paid once per pick. A string in `set` is an expression, so a literal string
needs inner quotes: `"mood": "'angry'"`. Declare every variable in `vars`; the player's saved state
replaces those defaults when a conversation starts.

### 2. Ink in Unity

```ink
// '*' = once-only choice, '+' = sticky. [Bracketed] text shows only in the choice.
VAR gold = 60
-> guard_intro                    // the story starts at the top: divert into a knot

=== guard_intro ===
The guard blocks the gate. #speaker:Guard
* {gold >= 50} [Offer 50 gold]   "Here, take it."
    ~ gold = gold - 50
    The guard pockets it and steps aside. #sfx:coins
    -> END
* [Leave]   You turn back. -> END
```

```csharp
using System;
using System.Collections.Generic;
using Ink.Runtime;

public sealed class InkConversation
{
    private readonly Story _story;
    public event Action<string, IReadOnlyList<string>> Line;          // text, tags
    public event Action<IReadOnlyList<Choice>> Choices;
    public event Action Ended;

    // Integration 2.x: new Story(inkFile.storyJson). 1.x: new Story(jsonTextAsset.text).
    public InkConversation(string storyJson, string savedState = null)
    {
        _story = new Story(storyJson);
        if (!string.IsNullOrEmpty(savedState)) _story.state.LoadJson(savedState);
        _story.onError += (message, type) => UnityEngine.Debug.LogError($"Ink {type}: {message}");
    }

    public void Advance()                                             // the UI calls this on "continue"
    {
        while (_story.canContinue)
        {
            string text = _story.Continue().Trim();
            if (text.Length == 0) continue;                           // logic-only lines print nothing
            Line?.Invoke(text, _story.currentTags);
            return;
        }
        if (_story.currentChoices.Count > 0) Choices?.Invoke(_story.currentChoices);
        else Ended?.Invoke();
    }

    public void Choose(Choice choice)
    {
        _story.ChooseChoiceIndex(choice.index);
        Advance();                                                    // the branch prints only now
    }

    public string Save() => _story.state.ToJson();
}
```

### 3. Yarn Spinner in Unity (3.x)

```yarn
title: GuardIntro
---
<<declare $gold = 60>>
<<declare $gate_open = false>>
Guard: You can't pass. #line:guard_001
-> Offer 50 gold <<if $gold >= 50>> #line:guard_002
    <<set $gold = $gold - 50>>
    Guard: ...fine. Go on through. #line:guard_003
    <<set $gate_open to true>>
    <<open_gate NorthGate>>
-> Leave #line:guard_004
    Guard: Good choice. #line:guard_005
===
```

- A `DialogueRunner` component plays a Yarn Project: `runner.StartDialogue("GuardIntro")`.
- `<<open_gate NorthGate>>` calls a method marked `[YarnCommand("open_gate")]`. On a `MonoBehaviour`
  instance method the first word is the **GameObject name** to find; on a static method all words are
  parameters. A command that returns `IEnumerator` or `YarnTask` holds the dialogue until it finishes.
- The UI is one or more Dialogue Presenters. Start from the built-in Line and Options Presenter and
  subclass `DialoguePresenterBase` only for a custom look.
- Game state crosses over through `runner.VariableStorage` (`TryGetValue("$gold", out float gold)`,
  `SetValue`). For saves, write a `VariableStorageBehaviour` backed by the save model.

## Check it

1. **Custom graph:** an EditMode test runs `DialogueValidator.Validate` on every dialogue asset. It
   reports missing targets, dead ends, undeclared variables, broken expressions and unreachable nodes.
2. **Ink:** the integration reports compile errors in the Console; `inklecate -o story.json story.ink`
   exits 1 on errors, for CI.
3. **Yarn:** errors show on the Yarn Project's Inspector; `ysc compile story.yarn` exits 1 on errors
   (an undeclared variable is only a warning).
4. Walk every choice path once in a test that picks choices by index, with a step limit.
5. Ask the user to play one conversation in the longest supported language and look for overflow.

## Gotchas

- **Display strings in the script** instead of line IDs turn localization into a rewrite. Yarn adds
  `#line:` IDs from the Yarn Project Inspector; Ink has none, so tag lines (`#id:guard_01`) or
  translate whole files.
- **A cost on a revisitable node** is paid on every visit. Put it on the choice.
- **Ink `*` versus `+`:** a looping hub menu built from `*` empties itself. Hubs use `+`.
- **Ink prints nothing after a choice** until `Continue()` runs again.
- **Ink integration 2.0** imports `.ink` as an `InkFile`; code that loaded the generated `.json`
  `TextAsset` must switch to `new Story(inkFile.storyJson)`.
- **Yarn 3 syntax in an older Yarn Project** (`<<once>>`, `<<detour>>`, `when:`) fails with "requires
  version 3 or later". Raise the project's language version.
- **The advance click also picks a choice.** The button press that finished the last line selects the
  first option on the same frame. Enable choices one frame later, or after the button is released.
- **Player still moves during dialogue.** Switch the action map (`input-systems`) instead of setting
  flags in ten scripts.
- **Typewriter effect** by rebuilding the string allocates per character and reflows words. Set the
  full text and raise `TMP_Text.maxVisibleCharacters`.
- **IL2CPP stripping** can remove command methods or JSON constructors that only reflection uses. Mark
  them `[Preserve]` or add a `link.xml`, and test on the device.

## References

- `references/ink-and-yarn.md`: read when writing or reviewing `.ink` or `.yarn` files (side-by-side
  syntax, weave, Yarn 3 additions, localization).
- `references/runner.md`: read when building or fixing a custom runner (schema, expression evaluator,
  runner, validation, tests).

## Related skills

- `save-systems`: persist narrative variables and seen flags.
- `unity-scriptableobjects`: dialogue as assets; `game-ui-ux`: text boxes and choice buttons.
- `visual-novel`, `rpg`: genres that compose this skill; `audio-design`: voice-over and barks.

## Version notes

Written for Unity 6.3 LTS with Ink 1.2 (ink-unity-integration 2.0) and Yarn Spinner for Unity 3.3. Yarn
2.x used Dialogue Views instead of Presenters. The C# here is compiled against small stand-ins for the
Ink API, not against the Ink package; check names against the installed version.
