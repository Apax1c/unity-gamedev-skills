---
name: audio-design
description: >
  Designs and wires game audio in Unity: AudioMixer groups, volume sliders in decibels, loudness,
  ducking music under dialogue, adaptive music, pooled SFX with variation and beat sync. Use when
  mixing a game, when sliders do nothing, footsteps repeat, music should react to combat, or the
  mix clips or pumps. Not for settings menu layout (`game-ui-ux`) or hit feedback tiers
  (`game-feel`).
---

# Audio design

Game audio is a mixing graph plus a music system. Every sound plays into a small set of mixer
groups that the settings sliders and ducking act on, and music reacts to play through layers and
segments instead of one loop.

## When to use

- Design mixer groups, volume sliders, ducking and a loudness target.
- Fix silent, clipped, repetitive or overlapping sounds.
- Build adaptive music, SFX variation, or beat-quantized gameplay.

**Not this skill:** settings menu layout goes to `game-ui-ux`; deciding which events get a sound
goes through `game-feel`'s feedback bundle. If the project uses FMOD or Wwise, keep the same
design and use that middleware's buses, events and ducking instead of `AudioMixer`.

## Workflow

1. **Inventory first.** List every `AudioSource` and its Output group; one with no group bypasses
   the sliders. Grep `Assets` for `PlayOneShot`, `PlayClipAtPoint` and `AudioSource` to find the
   code paths.
2. **Lay out groups**: `Master` with children `Music` (child `MusicDuck`), `SFX`, `Ambience`,
   `UI`, `Voice`. Route music sources to `MusicDuck`, so ducking and the slider never share a
   parameter.
3. **Expose one volume parameter per slider** (right-click the group's Volume, Expose, then rename
   it in Exposed Parameters) and map the 0..1 slider to decibels.
4. **Set headroom and a loudness target**: true peak at or below -1 dBTP; integrated loudness
   about -24 LUFS (±2) for console/PC and about -18 LUFS (±2) for handheld and mobile. Streaming
   targets such as -14 LUFS are not game targets.
5. **Duck** music under voice with Send + Duck Volume, or fade the `MusicDuck` parameter.
6. **Make music adaptive**: vertical layers for intensity, horizontal segments switched on bar
   lines, stingers for one-off events (see the reference).
7. **Vary repeated SFX** with an Audio Random Container or a clip array plus small pitch and
   volume offsets, played from a pool with a voice limit.
8. **Set import settings by role**: short SFX Decompress On Load or ADPCM, medium clips
   Compressed In Memory, music and ambience Streaming; Force To Mono for 3D sounds.
9. **Measure, then listen.** Ask the user to record a representative 2-5 minute session (Unity
   Recorder or OBS) and share the path, then run
   `ffmpeg -hide_banner -nostats -i capture.wav -af ebur128=peak=true:framelog=quiet -f null -`
   and compare `I:` and `Peak:` with step 4. Ask for a listen on phone speakers and headphones.

## Patterns

### 1. Sliders to mixer gain, saved and restored

```csharp
using UnityEngine;
using UnityEngine.Audio;

public class AudioSettingsService : MonoBehaviour
{
    [SerializeField] private AudioMixer mixer;
    // Must match the Exposed Parameters names exactly.
    private static readonly string[] Parameters = { "MasterVolume", "MusicVolume", "SfxVolume" };

    // Start, not Awake or OnEnable: the mixer's start snapshot can overwrite earlier SetFloat calls.
    private void Start()
    {
        foreach (string p in Parameters) Apply(p, PlayerPrefs.GetFloat(p, 0.8f));
    }

    public void SetVolume(string parameter, float slider01)     // call from the slider
    {
        PlayerPrefs.SetFloat(parameter, slider01);
        Apply(parameter, slider01);
    }

    private void Apply(string parameter, float slider01)
    {
        if (!mixer.SetFloat(parameter, ToDecibels(slider01)))
            Debug.LogError($"AudioMixer parameter '{parameter}' is not exposed.", mixer);
    }

    // Squaring spreads the audible change over the whole slider. -80 dB is the mixer floor.
    // WRONG: SetFloat(p, slider01): 0.5 is +0.5 dB (no change) and 0 is full volume.
    public static float ToDecibels(float slider01)
    {
        float gain = Mathf.Clamp01(slider01);
        return 20f * Mathf.Log10(Mathf.Max(gain * gain, 0.0001f));
    }
}
```

### 2. Ducking music under voice

In the mixer: add **Duck Volume** to the `Music` group and a **Send** on `Voice` that targets it,
then raise the Send level from -80 dB. Start at threshold -30 dB, ratio 4:1 to 8:1, attack up to
10 ms, release 300-500 ms. From code, fade the separate duck parameter:

```csharp
using System.Collections;
using UnityEngine;
using UnityEngine.Audio;

public class MusicDucker : MonoBehaviour
{
    [SerializeField] private AudioMixer mixer;
    [SerializeField] private float duckedDb = -12f;
    [SerializeField] private float fadeSeconds = 0.25f;
    private Coroutine _fade;

    public void SetDucked(bool active)
    {
        if (_fade != null) StopCoroutine(_fade);
        _fade = StartCoroutine(Fade(active ? duckedDb : 0f));
    }

    private IEnumerator Fade(float goal)
    {
        mixer.GetFloat("MusicDuck", out float from);        // not "MusicVolume": that is the slider
        for (float t = 0f; t < fadeSeconds; t += Time.unscaledDeltaTime)
        {
            mixer.SetFloat("MusicDuck", Mathf.Lerp(from, goal, t / fadeSeconds));
            yield return null;
        }
        mixer.SetFloat("MusicDuck", goal);
    }
}
```

### 3. Varied, pooled SFX with a voice limit

```csharp
using UnityEngine;
using UnityEngine.Audio;

[CreateAssetMenu(menuName = "Audio/Sfx Cue")]             // in its own file, SfxCue.cs
public class SfxCue : ScriptableObject
{
    public AudioClip[] clips;
    public AudioMixerGroup output;
    [Range(0f, 1f)] public float volume = 1f;
    [Range(0f, 3f)] public float pitchSemitones = 1f;
    [Range(0f, 1f)] public float spatialBlend = 0f;       // 0 = 2D, 1 = 3D
    public float minInterval = 0.05f;                     // ten coins in one frame = one sound

    [System.NonSerialized] private int _last = -1;
    [System.NonSerialized] public float LastPlayed = float.NegativeInfinity;

    public AudioClip Pick()                               // never the same take twice in a row
    {
        if (clips.Length == 0) return null;
        if (clips.Length == 1) return clips[0];
        int i = Random.Range(0, _last < 0 ? clips.Length : clips.Length - 1);
        if (_last >= 0 && i >= _last) i++;
        _last = i;
        return clips[i];
    }
}

public class SfxPlayer : MonoBehaviour                    // SfxPlayer.cs
{
    [SerializeField] private int voices = 16;
    private AudioSource[] _sources;
    private int _next;

    private void Awake()
    {
        _sources = new AudioSource[voices];
        for (int i = 0; i < voices; i++)
        {
            var go = new GameObject($"Voice {i}");
            go.transform.SetParent(transform);
            _sources[i] = go.AddComponent<AudioSource>();
            _sources[i].playOnAwake = false;
        }
    }

    public void Play(SfxCue cue, Vector3 position)
    {
        if (Time.unscaledTime - cue.LastPlayed < cue.minInterval) return;
        AudioClip clip = cue.Pick();
        if (!clip) return;
        cue.LastPlayed = Time.unscaledTime;

        AudioSource s = _sources[_next];                  // round robin: the oldest voice is stolen
        _next = (_next + 1) % _sources.Length;
        s.transform.position = position;
        s.clip = clip;
        s.outputAudioMixerGroup = cue.output;
        s.volume = cue.volume;
        s.spatialBlend = cue.spatialBlend;
        s.pitch = Mathf.Pow(2f, Random.Range(-cue.pitchSemitones, cue.pitchSemitones) / 12f);
        s.Play();
    }
}
```

Without code: an **Audio Random Container** asset (Shuffle, Avoid Repeating Last, volume and pitch
randomization) assigned to `AudioSource.resource` (Unity 6 and newer; on Unity 2022 use the script above).

### 4. Beat-synced events

```csharp
using UnityEngine;

public class BeatClock : MonoBehaviour
{
    [SerializeField] private AudioSource music;
    [SerializeField] private double bpm = 120.0;
    private double _startDsp;

    public double SecondsPerBeat => 60.0 / bpm;
    public double SongTime => AudioSettings.dspTime - _startDsp;   // negative until the start

    private void Start()
    {
        _startDsp = AudioSettings.dspTime + 0.2;      // a little ahead, so the start is exact
        music.PlayScheduled(_startDsp);
    }

    // dspTime of the next beat: pass it to PlayScheduled for sample-accurate hits.
    public double NextBeatDsp()
    {
        double beats = System.Math.Floor(SongTime / SecondsPerBeat) + 1.0;
        return _startDsp + System.Math.Max(beats, 0.0) * SecondsPerBeat;
    }
}
```

`dspTime` advances in audio-buffer steps, so smooth it against `Time.unscaledDeltaTime` before
moving visuals with it.

## Gotchas

- **Slider values used as dB.** 0.5 is +0.5 dB and 0 is full volume. Convert first.
- **Volume resets on scene start**: `SetFloat` ran in `Awake` or `OnEnable`. Apply in `Start`.
- **`SetFloat` returns false** and nothing changes: the parameter is not exposed, or its name
  differs. Check the return value.
- **A snapshot transition stops affecting a parameter** after `SetFloat` took control of it. Use
  `ClearFloat`, or keep snapshot and script parameters apart.
- **Sources with an empty Output** ignore sliders, snapshots and ducking. So does
  `AudioSource.PlayClipAtPoint`, which also creates a GameObject per call.
- **Changing `pitch` on a source used with `PlayOneShot`** bends every sound still playing on it.
- **Time scale does not slow audio.** Pausing with `Time.timeScale = 0` leaves sound running; use
  `AudioListener.pause = true` and set `ignoreListenerPause` on music and UI sources.
- **A 3D sound is inaudible or never fades**: the listener sits on a far camera, or Min/Max
  Distance is left at 1/500. In 2D games keep `spatialBlend` at 0 or place the listener on the
  player.
- **Pumping.** Lengthen release (300-500 ms) or lower the ratio.
- **Beat sync from `Time.time`** drifts. Use `dspTime` and `PlayScheduled`.
- **Web**: browsers block audio until the first click or tap, and mixer effects are limited. Start
  music from a button press and test there.

## References

- `references/adaptive-music.md`: read when building layered or segmented music: stem sync,
  bar-quantized switches on two sources, stingers, an intensity value with hysteresis.

## Related skills

- `game-feel`: the feedback bundles that trigger impact sounds.
- `game-ui-ux`: the settings screen that holds the volume sliders.
- `unity-build-size`: audio import settings when the build is too large.
- With Unity's official plugin installed, its `audio-setup-mixers` and `optimize-audio` skills
  work on the live Editor.

## Version notes

- Loudness targets: Sony ASWG-R001 (-24 ±2 LKFS home, -18 ±2 LKFS portable, true peak not above
  -1 dBTP), measured to ITU-R BS.1770.
