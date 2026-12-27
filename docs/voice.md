# Voice: speaking a scroll

`godcode speak` turns spoken words into a scroll, reads it back, and runs it when a person says yes.

```bash
godcode speak --words "Declare total as five plus three. Reveal total."   # offline
export ELEVENLABS_API_KEY=...      # never write the key in a file you commit
export ELEVENLABS_VOICE_ID=...
godcode speak recording.mp3 --tongue zu --say answer.mp3
```

## Four promises

1. **The same words always shape the same scroll.** Shaping is fixed rules, not a model's guess.
2. **You see it before it runs.** The words heard, the scroll, and a plain summary are shown first. Without a yes, or `--run`, nothing runs.
3. **A likely mishearing stops the run.** If a name was never declared, the scroll is shown and not run.
4. **Power is never granted by voice.** Runs are always sandboxed, and a spoken `DECLARE PERMISSION` is refused.

A recording is sent to ElevenLabs to be heard. Ask people before you record them.

## How to say it

| To write | Say |
|---|---|
| `"good day"` | quote good day unquote |
| `daily_total` | daily total |
| `+ - * /` | plus, minus, times, divided by |
| `> < >= <= IS` | is greater than, is less than, is at least, is at most, equals |
| `[1, 2]` | open list one comma two close list |
| `( )` | open bracket, close bracket |
| `ENDIF ENDFOR ENDWHILE ENDTRY` | end if, end for, end while, end try |
| `greet(name, age)` | greet with name and age |
| a new line | a pause that ends a sentence, or "new line" |

`BEGIN CREATION` and `END CREATION` are added when they are not said, and so are the brackets of `REVEAL`. Number words are English in every tongue for now; digits work everywhere.

## Which tongues can be heard and spoken

From the ElevenLabs documentation, December 2026. Accuracy is their word error rate band for Scribe v2, not ours.

| Tongue | Hearing | Speaking (Eleven v4) |
|---|---|---|
| English | listed, 5% or less | listed |
| Setswana | **not listed** | listed |
| isiZulu | listed, 25 to 50% | listed |
| Igbo | listed, 25 to 50% | **not listed** |
| Nigerian Pidgin | **not listed** | **not listed** |

For Setswana, `--hear-as nso` asks the ear to listen as Northern Sotho, a close sister language that is listed. This is an experiment and has not been measured. Speakers' recordings, with consent, will tell us.
