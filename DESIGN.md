---
name: Mockingbird
description: A local-first interview rehearsal system with a shared Signal interface.
colors:
  paper-white: "#ffffff"
  paper-sheet: "#fffefd"
  paper-ground: "#fffaf7"
  paper-sunk: "#f5eae9"
  paper-rule: "#e2d3d4"
  paper-rule-strong: "#977780"
  paper-ink: "#2b1821"
  paper-quiet: "#715c64"
  paper-faint: "#776268"
  studio-ground: "#21171d"
  studio-raised: "#38242d"
  studio-sunk: "#190f15"
  studio-rule: "#513740"
  studio-rule-strong: "#9f6e7d"
  studio-ink: "#fff9f1"
  studio-quiet: "#d7bec4"
  studio-faint: "#bf9fa9"
  redline: "#e43b4a"
  redline-document: "#bb2337"
  redline-deep: "#941a2c"
  redline-live: "#ff645e"
  redline-bright: "#ff756d"
  studio-button: "#f95057"
  studio-button-ink: "#240f16"
  studio-logo: "#fb434e"
  cue-amber: "#dd9a24"
  cue-amber-ink: "#765005"
  plum: "#351923"
  plum-raised: "#603241"
  plum-rule: "#68404a"
  plum-ink: "#fff9f5"
  plum-quiet: "#e5c9ce"
  plum-action: "#ff756f"
  plum-action-ink: "#2a0d15"
  review-quote: "#9a2136"
  wave-shadow: "#a91a40"
  wave-red: "#fd4356"
  wave-peach: "#ff896c"
  wave-coral: "#ff424c"
  wave-light: "#f9ad92"
  interviewer-shadow: "#854253"
  interviewer-rose: "#e5988d"
  interviewer-rose-gold: "#ffdbb2"
  interviewer-blush: "#e69d86"
  interviewer-light: "#ffedd9"
  cue-paper: "#f5e8be"
typography:
  display:
    fontFamily: "Space Grotesk, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "clamp(2.35rem, 1.65rem + 2.8vw, 3.35rem)"
    fontWeight: 600
    lineHeight: 1.14
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "Space Grotesk, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "clamp(1.5rem, 1.1rem + 1.8vw, 1.95rem)"
    fontWeight: 600
    lineHeight: 1.14
    letterSpacing: "-0.035em"
  title:
    fontFamily: "Space Grotesk, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 600
    lineHeight: 1.14
    letterSpacing: "-0.035em"
  body:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: "normal"
  label:
    fontFamily: "Space Grotesk, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 600
    lineHeight: 1.55
    letterSpacing: "0.1em"
rounded:
  control: "6px"
spacing:
  s-1: "0.25rem"
  s-2: "0.5rem"
  s-3: "0.75rem"
  s-4: "1rem"
  s-5: "1.5rem"
  s-6: "2rem"
  s-7: "3rem"
  s-8: "4.5rem"
components:
  button-primary-document:
    backgroundColor: "{colors.redline-document}"
    textColor: "{colors.paper-white}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "10px 15px"
    height: "44px"
  button-primary-document-hover:
    backgroundColor: "{colors.redline-deep}"
    textColor: "{colors.paper-white}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "10px 15px"
    height: "44px"
  button-primary-studio:
    backgroundColor: "{colors.studio-button}"
    textColor: "{colors.studio-button-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "10px 14px"
    height: "44px"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.paper-quiet}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "10px 15px"
    height: "44px"
  field-document:
    backgroundColor: "{colors.paper-sheet}"
    textColor: "{colors.paper-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "12px"
  navigation-active:
    backgroundColor: "transparent"
    textColor: "{colors.paper-ink}"
    typography: "{typography.title}"
    height: "80px"
  chip-pending:
    backgroundColor: "transparent"
    textColor: "{colors.cue-amber-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "10px 15px"
    height: "44px"
  evidence-row:
    backgroundColor: "transparent"
    textColor: "{colors.paper-ink}"
    typography: "{typography.body}"
    padding: "12px"
    height: "44px"
  chip-live:
    backgroundColor: "transparent"
    textColor: "{colors.redline-document}"
    typography: "{typography.label}"
    padding: "4px 9px 4px 7px"
  evidence-quote:
    backgroundColor: "{colors.paper-sunk}"
    textColor: "{colors.review-quote}"
    rounded: "{rounded.control}"
    padding: "12px 16px"
  card-document:
    backgroundColor: "{colors.paper-sheet}"
    textColor: "{colors.paper-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "32px"
  card-studio:
    backgroundColor: "{colors.studio-raised}"
    textColor: "{colors.studio-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "24px"
---

# Design System: Mockingbird

## Signal

Signal is Mockingbird’s official palette. It follows the selected DDD-34 direction for Plan, Interview and Report. The shared implementation lives in `ui/src/lib/theme.css`. The SVG mark, favicon and standalone HTML export carry matching colours so they also work offline.

All planning, review and settings pages share warm paper and a plum sidebar. During the interview the whole screen shifts to a darker ground. Use a quiet surface behind questions and keep colour independent of answer quality.

### Colour roles

| Surface | Ground | Text | Accent |
| --- | --- | --- | --- |
| Plan, Report and supporting pages | Paper #fffaf7 | Ink #2b1821, secondary #715c64 | Crimson #bb2337 with white labels |
| Navigation and summaries | Plum #351923 | Ivory #fff9f5, secondary #e5c9ce | Coral #ff756f with #2a0d15 labels |
| Interview | Studio #21171d, panel #38242d | Ivory #fff9f1, secondary #d7bec4 | Live text #ff645e, controls #f95057 with #240f16 labels |
| Quoted evidence | Blush #f5eae9 | Wine #9a2136 | Plum rule |
| Questions awaiting approval | Amber wash #f5e8be | Amber ink #765005 | Amber #dd9a24 on dark surfaces |

The bird uses #e43b4a on paper and #fb434e in the studio. Use the darker crimson for text on paper. Use the brighter coral for live text. Keep the soft rules for grouping and the stronger rules for control edges.

### Voice illustration

The interview opens with a still rose gold wave. Interviewer playback animates it in rose gold. The wave switches to coral during microphone capture, then returns to rose gold. Plan keeps its coral illustration. Match the status dot to the speaker and keep the state visible in text. The lines stay still on Plan, between turns and with reduced motion enabled. Report players use the recorded samples.

## Typography

Use Space Grotesk at weight 600 for headings and the current question, with a tight line height of 1.1 to 1.2. Scale long prompts down so that the question and controls remain accessible. Keep Archivo for the wordmark. Use Public Sans for body copy and Azeret Mono for timestamps, counts and identifiers. All four fonts load from the local bundle.

## Layout

Use one sticky navigation bar across the app. The 80px desktop bar has a 3px active underline. The live interview keeps Plan, Interview and Report alongside the reader, timer and Leave control. Measure the bar as it wraps and use its actual height for the panels below.

- **Plan** uses a 38% plum column for the title, expected duration and approval. The paper column holds the editable running order with round names, times and per-round actions. Keep the source, evidence and scoring criteria available before approval.
- **Interview** pairs the current prompt with a microphone illustration in the studio. Keep the transcript and typing controls available alongside voice controls. Show the submitted answer while waiting and preserve it on failure.
- **Report** uses a 32% plum column for the question list, overview and export. Group evidence, transcript and delivery by question ID. Use the candidate’s own words for quotations. Keep the original transcript accessible after a correction and retain the full assessment in Overview.
- **Library, History, Compare, Settings and Setup** use the same 32% plum sidebar as Report. Keep repeated rows flat and separate them with thin rules. The report chooser, transcript check and Overview keep this layout throughout review.

## Controls

Use `Dropdown` for option lists, `ActionMenu` for secondary actions and `Hint` for short explanations on hover, focus or click. Keep privacy, consent and deletion consequences visible when making a decision. Use numbers for content, timing and navigation only.

Use a 6px radius for primary buttons and fields, a 1px border for secondary controls and a 2px focus outline. Keep the active navigation item and selected question distinct without relying on colour alone. Show approval and recording states in words. Use simple labels for controls and reserve inline icons for familiar actions.

## Do's and Don'ts

### Do:

- Use crimson and coral for primary actions, live status and the bird mark.
- Do use amber only for model-written content that still needs human approval.
- Do keep evidence checkable with numbers, timestamps, quotes, and visible denominators.
- Do preserve the paper and studio room distinction across new surfaces.
- Do keep touch targets at least 44px high and retain reduced-motion behaviour.

### Don't:

- Don't use green, red, or any accent to imply answer quality during an interview.
- Don't turn repeated evidence into a wall of individually elevated cards.
- Don't soften the system with large corner radii, pill controls, decorative colour gradients, or ornamental colour.
- Don't hide latency. Use the implemented sweep, progress, and plain-language waiting states.
