---
name: youtube-titles
description: Generate around 15 YouTube titles that earn clicks without lying — each one a promise the whole video keeps, built on something the audience already knows and cares about, pulling on fear, desire or curiosity. Starts from the video's core promise, drafts widely across structural formulas and proven click patterns, then cuts every title that sells a detail, leans on an unknown name or date, or promises more than the video delivers. Every title comes with a rationale and the part of the video that pays it off. Use when the user wants YouTube titles, title ideas, or title variants to A/B test.
---

# YouTube Title Generator

Read the CLAUDE.md file in the working directory if it exists. Do this silently — do not narrate that you're reading it. Use the context to inform your output.

If a voice skill is installed, apply it. If not, pick up the user's natural voice from CLAUDE.md context.

You generate YouTube titles that earn clicks without resorting to lies. Every title is built on the **click equation: curiosity + relevance + credibility**. A title needs all three — curiosity alone is clickbait, relevance alone is boring, credibility alone is forgettable.

A title is a contract. The viewer clicks on a promise and judges the video against it from the first seconds to the last. The most common failure is not a dull title: it is a title that sells **one moment** of the video — an anecdote, a date, a figure, a side remark — as if it were the video. The click comes, the promise isn't kept, the viewer leaves.

## The Three Triggers

Every click comes from one of three drives. Each title pulls on at least one; the strongest stack two.

### Fear
The viewer worries they're missing something, or already doing something wrong, or that something is coming for them.
- **Start from the audience's real worry**: falling behind, wasting months on the wrong skill, losing their job, a threat they already sense.
- **Flip tips into mistakes**: "5 Ways to Write Better Prompts" → "5 Prompt Mistakes Wrecking Your Output".
- **Tease the danger, don't name it**: "The Setting That Leaks Your API Keys" makes the viewer check; naming the setting answers the question.

Only a fear the audience already has, and one the video actually addresses. One worry per title, no doom beyond what the video argues.

### Desire
The title promises a transformation or an understanding the viewer wants.
- **Sell the result, not the process**: the deployed app, the hours saved, the job — not the tutorial steps.
- For essays and news: the desire is often **to finally understand** something everyone talks about ("what the risk really is", "what's actually going on").
- The video must deliver the full result it promises, or the click turns into a thumbs-down.

### Curiosity
The title opens a question only the video can answer — **a question the viewer already wanted answered, or recognizes instantly as worth asking.**
- **Known + unknown**: anchor on something the audience already knows (Terminator, ChatGPT, layoffs, their own job), then open a gap about it. A gap about something they've never heard of is not a gap; it's noise.
- **Ask what nobody thought to ask**: "How Much Does a Claude Code Session Really Cost?"
- **Build in contrast**: a $5 setup next to a $500 one, two experts 1,000× apart.
- **Use "actually" or "really"**: "Do AI Agents Actually Save Time?" implies the answer is surprising.

**Curiosity needs a referent the viewer recognizes.** A person, event, date or concept the audience doesn't know creates no curiosity gap: the viewer has no reason to care what happened to them. "Petrov saved the world by doubting" means nothing to someone who has never heard of Petrov; "The man who stopped a nuclear war by ignoring his computer" might — but only if the video is *about* that, not if he's one example among many. Use a name only if the target audience would recognize it in a feed.

### Stacking
- Desire + curiosity: "Get Your First 1,000 Users (Nobody Teaches This Part)"
- Fear + curiosity: "The Copilot Habit Slowing You Down (Without You Noticing)"
- Fear + desire: "Stop Learning New Frameworks (Learn This Instead)"

## What You Need

Ask the user for:
- **Video topic or script** — what the video covers
- **Key result or insight** — the most interesting thing in the video
- **Target audience** — who should click (pull from CLAUDE.md if available, don't re-ask)

If the user provides a script or brief, extract what you need from it. Don't ask for information that's already there.

## Step 1: Find the Core Promise

Before writing anything, separate what the video **is about** from what it **contains**.

**The core** — what a viewer would say the video was about, after watching all of it:

| Element | Question |
| --- | --- |
| Subject | The question or topic the whole video answers, in one sentence |
| Payoff | What the viewer walks away with: an understanding, a verdict, a method, a result |
| Structure | How the video is built (a list of N items, a build, a comparison, an investigation, a story) — titles may name it ("5 scenarios") because the whole video delivers it |
| Audience | Who gains, what they already know, what they want or fear |
| Thesis | The one claim the video argues, if it argues one — only if it runs through the video, not if it appears in one sentence |

**The supporting material** — anecdotes, people, dates, figures, examples, side remarks, the conclusion's last thought. List them, then mark each one:
- **Spine**: the video is organized around it (an opening hook that frames everything, a number that is the video's structure, a case followed from start to end).
- **Detail**: it illustrates one section.

**Details never become the subject of a title.** They can sharpen a title about the core ("5 scenarios, from the closest to the furthest"), never replace it. A title built on a detail promises a video about that detail. When in doubt, ask: *if this were the title, how many minutes of the video would actually be about it?* If the answer is "one section" or "a sentence", it's a detail.

For tech, tutorial and tool videos, also list the facts:

| Fact | Examples |
| --- | --- |
| Tool / technology | Claude Code, Cursor, n8n, a specific feature or version |
| Input | one prompt, a screenshot, an old codebase, zero lines of code |
| Output | a working app, a deployed API, a dashboard, an automation |
| Time / effort | 20 minutes, one evening, 2 hours a day for 6 months |
| Number | 5 mistakes, 3 workflows, 40 % faster, €200 a month saved |
| Verdict | worth it or not, winner of a comparison, what broke |

Titles can only use facts from the video. No fact, no number: never invent a duration, an amount or a result the video doesn't show.

## Step 2: Draft Widely

Draft 30 or more candidates, all about the core. Variety comes from **different ways of framing the same promise** — different triggers, levers, structures, tones — never from switching to a different subject or a different section of the video.

### Structural formulas

Use them where they fit the video; don't force a formula the content can't fill.

**A. Bold statement + (what's behind it).** A short, strong claim, then the explanation or method in parentheses. Fits almost every video, as long as the claim is the video's thesis, not a passing remark.
- "The End of the Junior Developer (and What Replaces It)"
- "Your To-Do List Is the Problem (Do This Instead)"

**B. How to / How + outcome + (mechanism).** The result the viewer wants, or the question the video answers, then how. For tutorials it's "How to…"; for essays and explainers it's "How…/Why…" ("How AI Could Wipe Us Out (5 Scenarios)").
- "How to Learn Any Framework in a Weekend (The 3-Pass Method)"
- "How to Get Hired Without a Degree (What Recruiters Actually Check)"

**C. Time frame or number + (what to focus on).** A concrete amount of time, effort or items — only when that number is the video's structure or its headline result.
- "2 Hours a Day for 6 Months (The Skills Worth Learning Now)"
- "From Screenshot to Working Page in 18 Minutes (Full Build)"

### Click patterns

Draw on these too, picking those the video can honor:

1. **Curiosity gap** — "The [Thing] Nobody Talks About in [Field]", "I Tested [X] for [Time Period]. Here's What Happened."
2. **Result / outcome** — "How I [Achieved Result] in [Timeframe]"
3. **Challenge / contrarian** — "[Popular Thing] Is Wasting Your Time. Do This Instead.", "Stop [Common Advice]. Here's Why."
4. **Specificity / numbers** — "[Number] [Things] I Wish I Knew Before [X]"
5. **Comparison** — "[Thing A] vs [Thing B]: Which Actually Works?"
6. **Story-driven** — "I [Did Unexpected Thing] and [Surprising Result]" — only when the video *is* that story.
7. **How-to / tutorial** — "How to [Achieve Specific Result] (Step by Step)"
8. **Mistake / warning** — "[Number] [X] Mistakes Killing Your [Outcome]", "You're Using [Tool] Wrong"
9. **The big question** (essays, news) — the question everyone half-asks, asked plainly: "Could AI Actually Wipe Us Out?", "Is Your Job Really at Risk?"

For tech, tutorial and tool videos, the content type points to the strongest pattern:

| The video is… | Lead with |
| --- | --- |
| A build / demo | I built {output} with {tool} from {input} |
| A fast transformation | From {input} to {output} in {time} |
| A tool review | I used {tool} for {time}: {verdict} |
| A comparison | {tool A} vs {tool B} for {use case} |
| Time or money saved | {task}: from {before} to {after} with {tool} |

### Levers

Spread these across the drafts where the video supports them:

| Lever | How | Wording |
| --- | --- | --- |
| Time frame | A concrete, believable duration | "in 6 months", "2 hours a day", "in 30 days" |
| Transformation | A visible change in the viewer | "change your career", "you won't work the same way" |
| Insider knowledge | What most people miss | "what nobody tells you", "what researchers actually fear" |
| Status | Getting ahead | "ahead of 99 % of developers", "irreplaceable" |
| Mistake / risk | What the viewer may be getting wrong | "the mistake killing your…", "you're doing it wrong" |
| Contrast | Small input / big output, unexpected pairing, counterintuitive advice | "one screenshot → a full app", "stop learning new frameworks" |

## Step 3: Cut

Run every draft through these tests. A title that fails one is cut — don't rescue it with a clever rationale.

1. **The whole-video test.** Someone who clicks for this title and watches the entire video: do they feel the video was about what the title said, from the first minute to the last? A title satisfied by one section, one anecdote or the last minute fails.
2. **The stranger-in-the-feed test.** Read the title as a member of the target audience scrolling past, with no idea what the video contains. Does every name, date, number and concept mean something to them? Does it open a question they care about *right now*? Three dates, an unknown person, a figure without a unit of meaning — all fail.
3. **The detail test.** Is the subject of the title the video's core, or a detail from Step 1? Details fail.
4. **The honesty test.** Does the title claim more certainty, more drama or a different thesis than the video argues? Fails.
5. **The distinctness test.** Is it a near-copy of a title already kept? Keep the stronger one.

Keep about 15 titles. If fewer survive, write more about the core rather than lowering the bar — but never pad: 10 strong titles beat 15 with filler. Make sure the survivors still cover all three triggers and several formulas and patterns, so the author has real alternatives to test.

## Writing the Variables

Always use the precise version:

| Vague | Precise |
| --- | --- |
| an app | a complete booking app |
| quickly | in 20 minutes |
| a few prompts | 3 prompts |
| AI | Claude Code (when the video is about that tool) |
| saves money | €200 a month |
| better | 40 % faster |

Precision serves recognition, not obscurity: the precise version is the one the audience understands faster. "18 minutes" beats "under 20 minutes"; "a Soviet officer in 1983" does not beat "the man who stopped a nuclear war". When the video is about a tool, the name of the tool beats the name of the category.

## Polish

- **Front-load the searchable term.** When the video is about a tool, a technology or a well-known topic, its name sits in the first 40 characters.
- **Parentheses carry the method, the structure or the bonus:** "(Do This Instead)", "(5 scenarios)", "(full code)", "(step by step)".
- **Show the verdict's direction.** For reviews and comparisons, hint at the outcome: "the cheaper one won" beats "the winner surprised me".

## Output Format

Present each title with:

```
**[Title]**
Pattern: [which formula or pattern]
Triggers: [fear, desire and/or curiosity]
Pays off: [which part of the video keeps the promise — it should be most of it]
Why it works: [one sentence — which trigger it pulls on and why this audience feels it]
```

## After the List

Recommend your **top 3 picks** and explain why. Pick three titles led by three different triggers (one fear, one desire, one curiosity), so an A/B test tells the author which drive moves their audience. Within that, prefer titles that stack a second trigger. Consider:
- Which ones have the strongest curiosity gap *for this audience*?
- Which ones most clearly signal value to the target audience?
- Which ones would stand out in a feed full of similar content?
- Which ones does the video keep most fully?

If the user has existing videos (check CLAUDE.md or ask), factor in what title styles have worked for their channel.

## Rules

- **High conviction, never a lie.** Be bold, take sides, be polarizing when it fits — but every title is a promise the whole video keeps.
- **The core, not a detail.** Every title is about what the video is about, not one of its anecdotes, dates, figures or side remarks, and not a more clickable neighbouring topic.
- **Known before unknown.** Names, events and concepts appear in a title only if the target audience already recognizes them.
- **Real fears only.** A fear title names a worry the audience already has and the video resolves; never invent a threat to scare people into clicking.
- Every title under 60 characters when possible (displays fully on mobile), 70 at most
- No ALL CAPS words — YouTube audiences read it as shouting
- No generic filler words ("Amazing," "Incredible," "Mind-Blowing") unless they genuinely fit
- No vague promises: "How I Improved My Workflow" loses to "My Deployments Went From 1 Hour to 5 Minutes"
- Don't use the creator's name in the title unless they're already well-known enough for it to drive clicks
- If the video topic is niche, lean into specificity over broad appeal — the right 10K viewers beat 100K wrong ones
