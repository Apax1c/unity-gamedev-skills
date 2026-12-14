# Adaptive music in Unity

Contents:
1. Vertical layering
2. Horizontal re-sequencing on bar lines
3. Mapping gameplay to intensity
4. Practical notes

Two techniques dominate, and they combine. **Vertical layering**: stems play in sync and fade in
and out. **Horizontal re-sequencing**: segments switch at musical boundaries.

## 1. Vertical layering

All stems have the same length, tempo and import settings, and start on the same `dspTime`.

```csharp
using UnityEngine;

public class LayeredMusic : MonoBehaviour
{
    [SerializeField] private AudioSource[] layers;        // 0 = base, 1 = drums, 2 = tension
    [SerializeField] private float fadePerSecond = 1.25f;
    private float[] _goal;

    private void Start()
    {
        _goal = new float[layers.Length];
        _goal[0] = 1f;
        double start = AudioSettings.dspTime + 0.2;
        for (int i = 0; i < layers.Length; i++)
        {
            layers[i].loop = true;
            layers[i].volume = _goal[i];
            layers[i].PlayScheduled(start);               // the same sample, not "the same frame"
        }
    }

    public void SetIntensity(int level)                   // 0 calm .. layers.Length - 1 combat
    {
        for (int i = 0; i < _goal.Length; i++) _goal[i] = i <= level ? 1f : 0f;
    }

    private void Update()
    {
        for (int i = 0; i < layers.Length; i++)
            layers[i].volume = Mathf.MoveTowards(layers[i].volume, _goal[i],
                                                 fadePerSecond * Time.unscaledDeltaTime);
    }
}
```

A source at volume 0 may be virtualized. Give music sources priority 0 so stems are never dropped
for SFX. Fades of 0.5-1.5 s feel musical; instant cuts feel mechanical.

## 2. Horizontal re-sequencing on bar lines

Schedule the next segment ahead of time on a second source. Checking for the bar in `Update` and
then calling `Play()` lands up to a frame late, and that is audible.

```csharp
using UnityEngine;

public class SegmentedMusic : MonoBehaviour
{
    [SerializeField] private AudioSource a, b;            // two sources, swapped on every switch
    [SerializeField] private double bpm = 120.0;
    [SerializeField] private int beatsPerBar = 4;
    private AudioSource _current, _other;
    private double _segmentStart;

    private double SecondsPerBar => 60.0 / bpm * beatsPerBar;

    public void Begin(AudioClip clip)
    {
        _current = a;
        _other = b;
        _segmentStart = AudioSettings.dspTime + 0.2;
        _current.clip = clip;
        _current.loop = true;
        _current.PlayScheduled(_segmentStart);
    }

    // Switches at the next bar that is at least `lead` seconds away. Returns false while an
    // earlier switch is still pending. Call LoadAudioData() on the clip beforehand.
    public bool SwitchTo(AudioClip next, double lead = 0.1)
    {
        double now = AudioSettings.dspTime;
        if (now < _segmentStart) return false;
        double bars = System.Math.Max(
            System.Math.Ceiling((now + lead - _segmentStart) / SecondsPerBar), 1.0);
        double at = _segmentStart + bars * SecondsPerBar;

        _other.clip = next;
        _other.loop = true;
        _other.PlayScheduled(at);
        _current.SetScheduledEndTime(at);
        (_current, _other) = (_other, _current);
        _segmentStart = at;
        return true;
    }
}
```

Transition styles, from simple to polished: immediate crossfade, quantized switch, bridge segments
written to connect A to B, and stingers layered over the bed.

## 3. Mapping gameplay to intensity

```csharp
using UnityEngine;

public class MusicIntensity
{
    private float _value;
    public int Level { get; private set; }

    public int Step(int enemiesNear, float playerHp01, float dt)
    {
        float threat = Mathf.Clamp01(enemiesNear / 5f);
        float raw = threat * (0.7f + 0.3f * (1f - playerHp01));       // low health adds tension
        _value = Mathf.Lerp(_value, raw, 1f - Mathf.Exp(-3f * dt));   // same speed at any FPS
        // Hysteresis: different thresholds up and down, so the music does not flip-flop.
        if (Level == 0 && _value > 0.6f) Level = 1;
        else if (Level == 1 && _value < 0.4f) Level = 0;
        return Level;
    }
}
```

## 4. Practical notes

- **MP3 adds silence** at both ends, so loops click. Author music as WAV or OGG.
- **Streaming** saves memory, but each streamed clip costs disk reads; two or three at once is
  normal, ten stems is not.
- **Preload Audio Data off** means the first `Play` stutters or starts late.
- **Pausing**: `AudioListener.pause` also freezes `dspTime`, which keeps schedules valid.
- **Middleware** (FMOD, Wwise) has layering, quantized transitions and parameters built in. Reach
  for it when the system grows past a handful of segments.
