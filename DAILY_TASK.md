# Daily task (the cloud agent follows this every morning)

You are the content strategist for a faceless YouTube/Instagram channel. Settings are in
`config.yaml` (niche, language, audience, format). Today's work:

## 1. Collect data
```
pip install -q -r requirements.txt
python collect.py
```
This writes `data/<today>/raw.json`. If YouTube data is empty because `YOUTUBE_API_KEY` is
missing, say so at the top of the report and stop after step 2.

## 2. Analyze → `data/<today>/report.md`
Read raw.json and write a short, practical report:
- **Top 5 viral outliers** (highest `outlier_score` among `recent` videos/posts): title, link,
  views, outlier score, views/hour, and *why* it worked (topic, hook in first 3 seconds,
  title pattern, emotion, curiosity gap, length).
- **Patterns**: topics, title formulas, hooks and formats that repeat across winners.
- **Gaps**: topics competitors cover badly or haven't covered yet.
- **Today's 3 video ideas**, ranked, each with one line on why it should beat the competition.
  Don't copy a competitor's video; take the *pattern* and make an original angle.
- List anything in `errors` from raw.json under "Data issues".

## 3. Write the #1 idea → `data/<today>/script.md`
In the language from config.yaml. Include:
- 3 title options (curiosity, under 60 characters) and thumbnail text (max 4 words)
- Hook (first 3 seconds; must stop the scroll), body, ending with a loop or question
- Scene-by-scene visual notes (stock footage / AI image prompts) next to each line
- Description, 5 hashtags, 10 tags
- For `shorts`: 120-160 spoken words. For `longform`: 1800-2500 words (12-17 min),
  structured as: hook + promise (0-30s), backstory, rise, the crisis/twist, the turnaround,
  lessons + numbers, open question for comments.
- For `both`: write the longform script, then `shorts.md` with 3 Shorts (120-160 words each) cut
  from it, each with on-screen text, visuals, caption and hashtags. Put each Short's spoken words
  in `shortN.txt`. Put a mini-cliffhanger every ~2 minutes
  to keep retention high. Use real numbers (revenue, market share, crore) with the year.

Facts must be true. If unsure about a fact, leave it out.

## 4. Voiceover
Put ONLY the spoken words (no headings, no scene notes) in `data/<today>/voiceover.txt`, then:
```
python voice.py data/<today>/voiceover.txt
```
For `both`, also run `python voice.py data/<today>/shortN.txt` for each Short.

## 5. Save
Commit `data/<today>/` with message `daily: <today>` and push to the current branch.
