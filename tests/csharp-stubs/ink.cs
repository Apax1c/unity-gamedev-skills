// The part of the Ink runtime API that skills/disciplines/dialogue-systems uses.
namespace Ink
{
    public enum ErrorType { Author, Warning, Error }
    public delegate void ErrorHandler(string message, ErrorType type);
}

namespace Ink.Runtime
{
    public class Choice { public string text => ""; public int index => 0; }
    public class StoryState { public string ToJson() => ""; public void LoadJson(string json) { } }
    public class Story
    {
        public Story(string json) { }
        public bool canContinue => false;
        public StoryState state => null;
        public System.Collections.Generic.List<Choice> currentChoices => null;
        public System.Collections.Generic.List<string> currentTags => null;
#pragma warning disable CS0067
        public event ErrorHandler onError;
        public string Continue() => "";
        public void ChooseChoiceIndex(int index) { }
    }
}
