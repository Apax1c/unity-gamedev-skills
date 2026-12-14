# A custom dialogue runner in C#

Contents:
1. Graph schema and data classes
2. Expression evaluator
3. The runner
4. Validation
5. Tests and wiring

Build a graph interpreter, not a language. Loading uses Newtonsoft JSON
(`com.unity.nuget.newtonsoft-json`), because `JsonUtility` cannot read dictionaries.

## 1. Graph schema and data classes

Every node has exactly one of `choices`, `next` or `end`. A node without `line` runs its `set` and moves
on. The example graph is in `SKILL.md`.

```csharp
using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine.Scripting;

[Preserve] public sealed class DialogueGraph
{
    public string start;
    public Dictionary<string, object> vars = new();
    public Dictionary<string, DialogueNode> nodes = new();

    public static DialogueGraph Load(string json)
    {
        var graph = JsonConvert.DeserializeObject<DialogueGraph>(json);
        graph.vars = graph.vars.ToDictionary(v => v.Key, v => Normalize(v.Value));
        return graph;
    }

    // JSON integers arrive as long; keep every number a double so comparisons work.
    public static object Normalize(object value) =>
        value is string or bool ? value : Convert.ToDouble(value);
}

[Preserve] public sealed class DialogueNode
{
    public string speaker, line, next;
    public bool end;
    public Dictionary<string, object> set = new();
    public List<DialogueChoice> choices = new();
}

[Preserve] public sealed class DialogueChoice
{
    public string text, to;
    [JsonProperty("if")] public string condition;
    public Dictionary<string, object> set = new();
}
```

## 2. Expression evaluator

Supports numbers, `'strings'`, `true`, `false`, variables, `+ - * / %`, comparisons, `&&`, `||`, `!` and
parentheses. It cannot call anything, so dialogue files and mods cannot run code.

```csharp
using System;
using System.Collections.Generic;
using System.Globalization;

public sealed class DialogueException : Exception { public DialogueException(string m) : base(m) { } }

public sealed class Expression
{
    private readonly string _text;
    private readonly IReadOnlyDictionary<string, object> _vars;
    private int _pos;

    private Expression(string text, IReadOnlyDictionary<string, object> vars) { _text = text; _vars = vars; }

    public static object Evaluate(string text, IReadOnlyDictionary<string, object> vars)
    {
        var e = new Expression(text, vars);
        object value = e.Or();
        e.SkipSpaces();
        if (e._pos < text.Length) throw new DialogueException($"unexpected '{text[e._pos]}' in: {text}");
        return value;
    }

    public static bool Test(string text, IReadOnlyDictionary<string, object> vars) =>
        string.IsNullOrEmpty(text) || Cast<bool>(Evaluate(text, vars), text);

    private object Or()
    {
        object left = And();
        while (Take("||")) { bool r = Cast<bool>(And(), _text); left = Cast<bool>(left, _text) | r; }
        return left;
    }

    private object And()
    {
        object left = Compare();
        while (Take("&&")) { bool r = Cast<bool>(Compare(), _text); left = Cast<bool>(left, _text) & r; }
        return left;
    }

    private object Compare()
    {
        object left = Sum();
        if (Take("==")) return Equal(left, Sum());
        if (Take("!=")) return !Equal(left, Sum());
        if (Take("<=")) return Cast<double>(left, _text) <= Cast<double>(Sum(), _text);
        if (Take(">=")) return Cast<double>(left, _text) >= Cast<double>(Sum(), _text);
        if (Take("<")) return Cast<double>(left, _text) < Cast<double>(Sum(), _text);
        if (Take(">")) return Cast<double>(left, _text) > Cast<double>(Sum(), _text);
        return left;
    }

    private object Sum()
    {
        object left = Product();
        while (true)
        {
            if (Take("+")) left = Cast<double>(left, _text) + Cast<double>(Product(), _text);
            else if (Take("-")) left = Cast<double>(left, _text) - Cast<double>(Product(), _text);
            else return left;
        }
    }

    private object Product()
    {
        object left = Unary();
        while (true)
        {
            if (Take("*")) left = Cast<double>(left, _text) * Cast<double>(Unary(), _text);
            else if (Take("/")) left = Cast<double>(left, _text) / Cast<double>(Unary(), _text);
            else if (Take("%")) left = Cast<double>(left, _text) % Cast<double>(Unary(), _text);
            else return left;
        }
    }

    private object Unary()
    {
        if (Take("!")) return !Cast<bool>(Unary(), _text);
        if (Take("-")) return -Cast<double>(Unary(), _text);
        if (Take("("))
        {
            object inner = Or();
            if (!Take(")")) throw new DialogueException($"missing ')' in: {_text}");
            return inner;
        }
        SkipSpaces();
        if (_pos >= _text.Length) throw new DialogueException($"unexpected end of: {_text}");
        int start = _pos;
        if (_text[_pos] == '\'')
        {
            int close = _text.IndexOf('\'', _pos + 1);
            if (close < 0) throw new DialogueException($"unclosed string in: {_text}");
            _pos = close + 1;
            return _text.Substring(start + 1, close - start - 1);
        }
        while (_pos < _text.Length && (char.IsLetterOrDigit(_text[_pos]) || _text[_pos] is '_' or '.')) _pos++;
        string word = _text.Substring(start, _pos - start);
        if (word.Length == 0) throw new DialogueException($"unexpected '{_text[start]}' in: {_text}");
        if (word == "true") return true;
        if (word == "false") return false;
        if (char.IsDigit(word[0]))
            return double.TryParse(word, NumberStyles.Float, CultureInfo.InvariantCulture, out double n)
                ? n : throw new DialogueException($"bad number '{word}' in: {_text}");
        return _vars.TryGetValue(word, out object value)
            ? value : throw new DialogueException($"undeclared variable '{word}' in: {_text}");
    }

    private bool Equal(object a, object b) => a.GetType() == b.GetType()
        ? a.Equals(b) : throw new DialogueException($"compares two different types in: {_text}");

    private static T Cast<T>(object value, string text) => value is T t
        ? t : throw new DialogueException($"expected {typeof(T).Name}, got {value} in: {text}");

    private void SkipSpaces() { while (_pos < _text.Length && char.IsWhiteSpace(_text[_pos])) _pos++; }

    private bool Take(string token)
    {
        SkipSpaces();
        if (string.CompareOrdinal(_text, _pos, token, 0, token.Length) != 0) return false;
        _pos += token.Length;
        return true;
    }
}
```

`InvariantCulture` matters: with a system language that writes decimals with a comma, `double.Parse`
reads "0.5" wrongly or throws.

## 3. The runner

No `MonoBehaviour` and no UI types, so it runs in an EditMode test. Every line waits for the player:
the UI calls `Continue` or `Choose`.

```csharp
using System;
using System.Collections.Generic;

public sealed class DialogueGraphRunner
{
    private readonly DialogueGraph _graph;
    private DialogueNode _node;

    public event Action<string, string> Line;                    // speaker, line key
    public event Action<IReadOnlyList<DialogueChoice>> Choices;  // only the available ones
    public event Action Ended;
    public Dictionary<string, object> Vars { get; }
    public bool Running => _node != null;

    public DialogueGraphRunner(DialogueGraph graph, IReadOnlyDictionary<string, object> saved = null)
    {
        _graph = graph;
        Vars = new Dictionary<string, object>(graph.vars);
        if (saved != null)
            foreach (KeyValuePair<string, object> v in saved)
                if (Vars.ContainsKey(v.Key)) Vars[v.Key] = DialogueGraph.Normalize(v.Value);
    }

    public void Start() => Go(_graph.start);

    public void Continue()                                       // ignored while choices are open
    {
        if (_node != null && _node.choices.Count == 0) Go(_node.next);
    }

    public void Choose(DialogueChoice choice)
    {
        if (_node == null || !_node.choices.Contains(choice)) return;       // late or double click
        Apply(choice.set);                                       // pay on the transition
        Go(choice.to);
    }

    private void Go(string id)
    {
        for (int hops = 0; hops < 100; hops++)                   // nodes without a line do not wait
        {
            _node = _graph.nodes[id];
            Apply(_node.set);
            if (_node.end) { _node = null; Ended?.Invoke(); return; }
            if (_node.line != null) Line?.Invoke(_node.speaker, _node.line);
            if (_node.choices.Count > 0)
            {
                List<DialogueChoice> open = _node.choices.FindAll(c => Expression.Test(c.condition, Vars));
                if (open.Count == 0) throw new DialogueException($"{id}: no choice is available");
                Choices?.Invoke(open);
                return;
            }
            if (_node.line != null) return;
            id = _node.next;
        }
        throw new DialogueException($"{id}: nodes without lines loop forever");
    }

    private void Apply(Dictionary<string, object> set)
    {
        if (set.Count == 0) return;
        var updates = new Dictionary<string, object>();          // evaluate all, then commit
        foreach (KeyValuePair<string, object> s in set)
            updates[s.Key] = s.Value is string text ? Expression.Evaluate(text, Vars) : DialogueGraph.Normalize(s.Value);
        foreach (KeyValuePair<string, object> u in updates) Vars[u.Key] = u.Value;
    }
}
```

## 4. Validation

Evaluates every expression against the declared defaults, so typos, undeclared names and type mistakes
appear before anyone plays the conversation.

```csharp
using System.Collections.Generic;
using System.Linq;

public static class DialogueValidator
{
    public static List<string> Validate(DialogueGraph graph)
    {
        var problems = new List<string>();
        void CheckTarget(string where, string id)
        {
            if (id == null || !graph.nodes.ContainsKey(id)) problems.Add($"{where}: target '{id}' does not exist");
        }
        void CheckSet(string where, Dictionary<string, object> set)
        {
            foreach (KeyValuePair<string, object> s in set)
            {
                if (!graph.vars.TryGetValue(s.Key, out object current))
                { problems.Add($"{where}: sets undeclared variable '{s.Key}'"); continue; }
                try
                {
                    object v = s.Value is string t ? Expression.Evaluate(t, graph.vars) : DialogueGraph.Normalize(s.Value);
                    if (v.GetType() != current.GetType()) problems.Add($"{where}: changes the type of '{s.Key}'");
                }
                catch (DialogueException e) { problems.Add($"{where}: {e.Message}"); }
            }
        }

        CheckTarget("start", graph.start);
        foreach ((string id, DialogueNode node) in graph.nodes.Select(n => (n.Key, n.Value)))
        {
            int exits = (node.choices.Count > 0 ? 1 : 0) + (node.next != null ? 1 : 0) + (node.end ? 1 : 0);
            if (exits != 1) problems.Add($"{id}: needs exactly one of choices, next or end");
            if (node.next != null) CheckTarget(id, node.next);
            if (node.choices.Count > 0 && node.choices.All(c => !string.IsNullOrEmpty(c.condition)))
                problems.Add($"{id}: every choice has a condition, so all of them can be hidden");
            CheckSet(id, node.set);
            for (int i = 0; i < node.choices.Count; i++)
            {
                DialogueChoice choice = node.choices[i];
                CheckTarget($"{id} choice {i}", choice.to);
                CheckSet($"{id} choice {i}", choice.set);
                try { Expression.Test(choice.condition, graph.vars); }
                catch (DialogueException e) { problems.Add($"{id} choice {i}: {e.Message}"); }
            }
        }

        var seen = new HashSet<string>();
        var pending = new Stack<string>(new[] { graph.start });
        while (pending.Count > 0)
        {
            string id = pending.Pop();
            if (id == null || !graph.nodes.TryGetValue(id, out DialogueNode node) || !seen.Add(id)) continue;
            pending.Push(node.next);
            foreach (DialogueChoice c in node.choices) pending.Push(c.to);
        }
        problems.AddRange(graph.nodes.Keys.Where(id => !seen.Contains(id)).Select(id => $"{id}: unreachable"));
        return problems;
    }
}
```

## 5. Tests and wiring

```csharp
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;

public class DialogueTests
{
    private const string Json = @"{
      'start': 'intro', 'vars': { 'gold': 0, 'gate_open': false },
      'nodes': {
        'intro': { 'speaker': 'Guard', 'line': 'G1', 'choices': [
            { 'text': 'BRIBE', 'to': 'bribe', 'if': 'gold >= 50', 'set': { 'gold': 'gold - 50' } },
            { 'text': 'LEAVE', 'to': 'end' } ] },
        'bribe': { 'speaker': 'Guard', 'line': 'G2', 'set': { 'gate_open': true }, 'next': 'end' },
        'end': { 'end': true } } }";

    [Test]
    public void BribePathPaysOnceAndOpensTheGate()
    {
        DialogueGraph graph = DialogueGraph.Load(Json);
        Assert.IsEmpty(DialogueValidator.Validate(graph));
        var runner = new DialogueGraphRunner(graph, new Dictionary<string, object> { ["gold"] = 60 });
        IReadOnlyList<DialogueChoice> shown = null;
        bool ended = false;
        runner.Choices += c => shown = c;
        runner.Ended += () => ended = true;

        runner.Start();
        runner.Choose(shown.First(c => c.text == "BRIBE"));
        runner.Continue();

        Assert.IsTrue(ended);
        Assert.AreEqual(10d, runner.Vars["gold"]);
        Assert.AreEqual(true, runner.Vars["gate_open"]);
    }

    [Test]
    public void ValidatorNamesTheBrokenParts()
    {
        DialogueGraph graph = DialogueGraph.Load(Json.Replace("gold >= 50", "glod >= 50").Replace("'to': 'end'", "'to': 'ned'"));
        List<string> problems = DialogueValidator.Validate(graph);
        Assert.IsTrue(problems.Any(p => p.Contains("glod")));
        Assert.IsTrue(problems.Any(p => p.Contains("'ned'")));
    }
}
```

A project-wide test loads every dialogue `TextAsset` (`AssetDatabase.FindAssets("t:TextAsset",
new[] { "Assets/Dialogue" })`) and asserts that `Validate` returns nothing.

In the scene, one `MonoBehaviour` owns the runner, subscribes to its events, resolves keys with
`LocalizationSettings.StringDatabase.GetLocalizedString(table, key)` and passes text to the view. On
`Ended` it copies `Vars` back to the save model and returns control to the player.
