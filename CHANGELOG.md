# Changelog

Every release of Mockingbird. Dates are in Australian Eastern time.

## 1.3.0 - 2026-12-13

Role notes, the second half of the 1.3 wave after the plan library in 1.2.4.

### Added

- Write role notes on the Plan page, under the interview plan: what you know about the job, the
  team and the workplace, up to 1,000 words. Save them with Save notes. They stay with the plan
  when you save it to Library, and when you switch field for the same job.
- Add a file to your notes: a PDF, a Word document (.docx) or a text file (.txt, .md). Choose Add
  a file or drop the file on the box. The text goes into the box for you to check before you
  save. A PDF's headings and lists are marked where the PDF does not mark them. Old Word files
  (.doc), scanned PDFs and password-protected PDFs are refused with a note under the box.
- At the end of the interview, the interviewer answers your questions about the job by quoting
  your notes, or says it cannot answer. A reply taken from your notes names the section it came
  from on the History page, in the question review and in the HTML export.
- Mark a section of your notes with a heading ending in `[cannot answer]`, such as
  `## Salary [cannot answer]`, and questions about it are declined.

### Changed

- A question about pay or another amount of money is answered from your notes only when the
  answer gives an amount. "What is the salary?" is declined rather than answered with "Salary
  packaging and an employee share plan."
- List items in your notes are read as separate sentences, without their dashes or bullets.

### Fixed

- The menu on a narrow screen no longer scrolls up and down.

## 1.2.4 - 2026-12-13

### Added

- Save reviewed plans in Library and reuse the same questions. You can import and export
  plans, and choose whether to include the job description and role notes when exporting.

### Changed

- Cloud users need to confirm the updated notice once. It now lists role notes among the
  text sent to the selected provider. Recordings stay on this computer.
- Signal is now Mockingbird's colour palette. Plans and reports use warm paper and plum,
  with coral controls in the dark interview room. The bird icon and exported HTML reports
  use the same colours. Amber still marks questions awaiting approval.
- Plan keeps approval beside the running order. Interview pairs the question with a
  microphone display that responds to speech. Report groups evidence, transcript and
  delivery by question, with the full assessment available in Overview.
- Library, History, Compare, Settings, Setup and transcript review share the Signal sidebar.
  Secondary actions and explanatory text move into menus and keyboard-accessible hints.
- Interviewer playback drives a rose gold wave. The microphone drives a coral wave.
- Space Grotesk is bundled locally for headings and prompts.

## 1.2.3 - 2026-12-09

A fix to the end of the interview, found while testing 1.3.

### Fixed

- A question at the end with "should I" in it no longer ends the interview. "What should I bring
  on my first day?" is now answered or declined like any other question. Before, the interviewer
  thanked you and finished.
- Asking the interviewer to repeat itself at the end ("Sorry, could you say that again?", "What
  do you mean?") now repeats the closing question, rather than ending the interview.

## 1.2.2 - 2026-12-09

Interviewer fixes from live interviews on 1.2.

### Changed

- Questions you ask at the end about Mockingbird itself are answered more often, in everyday
  wording too: "Are you an AI?", "Can I clear out my old practice runs?". The interviewer now
  reads the whole page about how Mockingbird works, not one paragraph picked by its words, and
  still says only that page's own sentences. Each question now takes one model call, so a
  question it cannot answer can take a moment longer before the reply.
- Questions at the end about the job itself, such as its pay, hours, manager or office, are
  declined more reliably: there is no real employer behind the interview to answer them.

### Fixed

- A pause the speech recogniser misheard is still read as a pause: "Now learn it up carefully"
  for "Now line it up carefully", "You know, and I lined that up cleanly" for "Let me line that
  up cleanly", or "Third one, let me line that up" followed by a fragment. Before, the turn ended
  on it and the interviewer moved on or asked about the wrong thing.
- The interviewer no longer asks how you measured something when your answer already said how
  you know: "the logs showed repeated lookups", "we checked the line and found it was kinked",
  "we tested it with 200 users". A word like "monitoring" or "dashboard" on its own no longer
  counts, so "the depot dashboard" or "heart monitors" still gets the follow-up. Design
  questions are unchanged: there, naming what you would measure is the answer.
- The interviewer no longer asks how things turned out straight after you said so ("by the end
  of the shift I was reading the monitors without help"). Before, it only noticed the outcome
  one answer later. A claim with nothing behind it, like "after that it went well", still gets
  asked how you knew. On those turns the reply can take about a second longer.

## 1.2.1 - 2026-12-02

Fixes from live interviews on 1.2.0.

### Fixed

- A browser tab left open while Mockingbird was updated kept running the old version, so a fix
  could be on disk and never used. The page now loads the new version the next time you move
  between pages, never in the middle of one.
- More ways of buying time are read as a pause rather than an answer: "Hang on, I'll piece that
  together cleanly", "I'll pull that sequence together", "Let me lay that out logically".
  Before, the turn ended on them, and the next follow-up asked again or guessed at your story.
- After a very short answer, a follow-up written again no longer names a story you told for a
  different question. It is worded for your story only after an answer long enough to hold one.
- In a case question, a follow-up such as "What pain point did you identify...?" is now asked
  about what you would do, not what you did.
- Questions you ask at the end of a spoken interview are now answered. Spoken questions often
  come through without a question mark ("I'd ask how the team balances deadlines with
  technical debt"), and the interviewer thanked you and finished instead.

## 1.2.0 - 2026-11-28

Mockingbird now interviews for five more fields and writes questions from a job description. It
no longer needs an NVIDIA graphics card: the interviewer can run on a cloud provider with your own
API key. Answers can be corrected before they are scored, and two interviews can be compared side
by side. 1.1.0 was never released, so its changes are listed here.

### Added

- Interviews for data analytics, product management, UX design and project management, each
  with its own scored round and an unscored case question, and a general behavioural interview
  for any role. Software engineering keeps its own round and design question.
- A job description is read for its field first, and the plan page quotes the words that
  decided it. "Read it as another field" switches it when it reads wrong. Standard plans have a
  field picker.
- The planner writes questions from the duties in a job description that the question bank
  does not cover, at most one for each scored round. Each is checked by code and falls back to a
  bank question when it fails. On the plan page each one quotes its duty, and you can replace it,
  use a bank question instead, or keep it for future plans. Saving the plan approves it. Design
  and case questions stay curated.
- The job description is kept with the plan and with every interview, and can be read on the
  plan page, in the history page, in the report and in the exports.
- Questions written by the model and approved by you are kept in your own data folder, so an
  upgrade no longer loses them. An upgrade brings across the ones approved in 1.0, once.
- Reports, the history page and the exports name a question written by the model as one, with
  the duty it came from.
- One question bank shared by every field, with each competency mapped to O*NET work activities.
  Standard plans choose competencies by how much the field's occupations rate them.
- Among bank questions that fit a plan equally well, the one asked least recently is chosen, so
  practice runs vary.
- Each field has its own report advice, and its own order for which weak criterion the advice
  starts with.

- Settings can hand the interviewer to a cloud provider: OpenAI, OpenRouter, Google Gemini or
  Groq, through their OpenAI-compatible APIs, with your own key. Settings names what is sent (the
  job description, every question and the text of every answer) and what is not (your
  recordings), and asks you to confirm before anything is sent.
- Cloud models that passed the same measurement as the local model are listed with their
  results: Qwen3.8 27B on Groq's free tier and Gemini 3.5 Flash-Lite on Google's free tier. Any
  other model runs labelled as unmeasured.
- Your API key is encrypted with your Windows login and is never shown again after you save it.
  Uninstalling removes it.
- An interview and its report stay with the provider that held the interview. Scoring it with a
  different provider asks first, twice, and names where its answers would go.
- Cloud interviews show their token use and estimated cost in the interview header and the
  report.
- A first-run setup page finds the graphics card and asks where the interviewer runs before
  anything is downloaded: on this computer (about 5.6 GB), or in the cloud with spoken answers
  (about 2.5 GB) or typed answers (52 MB). Without a suitable card, a short check decides whether
  the processor recognises speech fast enough for spoken answers.
- Four Piper voices join the two LFM3-Audio voices: kristin and norman, trained on public-domain
  recordings, and hfc_female and ryan, trained on recordings licensed for non-commercial use only.
  Settings labels them, previews each one and downloads it on first use. Without a suitable card,
  an LFM3 voice gives way to kristin.
- After a spoken interview, the first report opens with a review of what was heard: each answer
  with its recording, what the recogniser heard and what was sent. Corrected answers are scored,
  the originals are kept beside them, and "Correct a transcript" on the report reopens the review
  later. Exports carry both versions.
- Two interviews can be compared side by side from the history page: each criterion's count,
  each question's answers with what they met and missed, and the delivery measurements.
- Any report exports as Markdown, for notes and documents.
- In cloud mode, the report can show example answers for up to three of the weakest scored
  answers, written by the cloud model from the question, your answer and what it missed. Each is
  labelled as written by the model and is never scored. Facts only you know are left as bracketed
  placeholders rather than invented.
- An interview can be left partway through with Leave in its header. What you answered stays in
  the history page, where it can be scored or deleted, and Settings can change again.
- A Settings page for the interviewer, the voice and speech recognition.
- A release workflow that builds the installer from a version tag and attaches it to a draft
  release.
- Each interview in the history page has a Transcript view: every question, answer and reply in
  order, with each answer's time, its recording where one was kept, and any correction with
  what was heard a click away.

### Changed

- The interviewer's prompts for each new field were chosen by measuring them on labelled
  answers. The software-engineering prompts are unchanged.
- The interview header names the provider and model that are reading your answers.
- Requests that change anything are refused when they come from another website.
- The installer's file properties name the product, version and publisher.
- When your first answer to a story question says only "we", or says only that it worked with
  no number to show it, the interviewer now asks once about your own part, or how it ended or
  how you knew it worked, where before it could move straight on. It counts as one of that
  question's follow-ups.
- The report's delivery figures are laid out as a list of measures in the history page and the
  HTML and Markdown exports, where before they ran together as one paragraph. The exports also
  set each piece of advice apart from the advice under it.
- The HTML export's transcript shows each question before its answers. Before, it held only
  your answers and the interviewer's replies.

### Fixed

- Saying "Let me think" or "I'll make that clearer" and pausing no longer counts as your answer.
  In live mode the interviewer keeps listening for up to 10 s and says nothing over you. After a
  longer silence it says "Take your time" and waits, and no follow-up is used up.
- In live mode, a new interview's first answer no longer starts with the last answer of the
  interview before it.
- Fixed follow-up lines now say what they ask about ("Why did you choose that approach?" rather
  than "Why that one?"), and they are needed less often: a follow-up the model wrote as a
  request without a question mark ("Walk me through what you did") is now kept.
- When a follow-up has to be written again, the model now rewords the fixed line for your
  story ("In that clinic research, which parts of the shift from phone to tablet were yours
  personally?"), and a rewrite that asks three things at once falls back to the fixed line.
- A follow-up that asks again, in new words, what an earlier follow-up on the same question
  asked ("How did you determine the inconsistency?" after "How did you identify the
  inconsistency?") is now replaced by a question about another part of your story.
- "When you built that dashboard, how big was the team and what held you back?" is no longer
  mistaken for a three-part question.
- Once you have said how you measured something ("we started tracking the rate of..."), the
  interviewer no longer asks what you measured.
- A follow-up that asks three things at once ("what was the situation, what did you do, and how
  did it turn out?") is now worded again to ask one.
- A word repeated where live mode cut an answer into slices is now kept only once.
- The voice bar no longer says nothing is uploaded when a cloud provider is reading the answers.
- When the app was updated but the old version was still running, pages showed a JSON parse
  error. They now say to restart Mockingbird.
- Reports now include the note on the design question: what you would build, the alternatives,
  the costs and what could go wrong. It was written but never shown, because the design answer
  was read as a story answer.
- Asked at the end what happens to their recording, or how they will get feedback, the
  interviewer now answers. Before, a cloud interviewer said it could not answer, and the local
  one could answer a different question.
- Asked "How will I know how I did?" or "When do I see my results?", the interviewer now says
  the results come in the report. Before, it said it could not answer.
- A question about the job that names the job title, such as what support new nurses get on the
  ward, is now declined. Before, the interviewer could answer it with how many questions the
  interview has.
- When you have already said how a story ended, in words like "they kept the budget" or "no
  incidents since", the interviewer no longer asks what happened in the end.
- A short outcome said as a sentence of its own, such as "They signed anyway.", now counts as
  how the story ended, in the report and during the interview. Before, it was too short to
  count. "It went fine." still does not count.
- On Groq, the interviewer's rewritten follow-up questions were cut off at 128 characters and
  then thrown away, so a stock question was asked instead. Groq now gets room for the whole
  sentence. A rewrite that opens with a remark such as "You mentioned..." before its one
  question is now asked without the remark, rather than thrown away.
- Leaving an interview while an answer was still being read could be undone when that answer
  finished. Leave now waits for the answer, then ends the interview.
- Refreshing the interview page while an answer was being read could bring back the interview as
  it was before that answer. A refresh now only reads the interview.
- Each edit on the plan page wrote a temporary file into the Mockingbird folder to check the
  plan, so editing failed where that folder could not be written to. The plan is now checked
  without a file.
- Once you have said how a story ended, a later "it went well overall" on the same question no
  longer brings a question about what happened in the end.
- A follow-up such as "How did you know it worked?" or "How did you know it was safe to start?"
  is now kept as the interviewer wrote it. Before, it could be swapped for a stock question, or
  counted as asking how the story ended.
- A figure given alongside "we never measured it" now counts as unchecked, so the interviewer can
  ask how you know it.
- A follow-up that asks which part was "personally yours", or "how did you know for sure that
  ...", is now read as asking about your own part or how you knew. Before, it could be swapped
  for a stock question.
- A question you asked the interviewer that ran onto a line starting "2." or a quotation mark is
  now shown whole in the report. Before, the history page split it in two.
- A report scored on a single criterion now shows it in the criteria table. Before, it was
  printed as a line of plain text.
- Asked about the role, the interviewer no longer says it can read your job description back to
  you, which it never could.
- The HTML export lists the model that read the interview by its parts (mode, host, model).
  Before, it printed them as raw data.

## 1.0.1 - 2026-11-08

A licence-notice fix. The app works exactly as before.

### Fixed

- The installer ships sherpa-onnx, whose compiled files contain espeak-ng (GPL-3.0-or-later).
  1.0.1 adds the GPL text in the `LICENSES` folder and lists the exact espeak-ng and
  piper-phonemize sources in `THIRD_PARTY_NOTICES.md`. Mockingbird never calls that code, and its
  own code stays MIT.

## 1.0.0 - 2026-11-08

The first release: a Windows installer for a mock software-engineering interview that runs
entirely on your own computer.

### Added

- A structured interview run by Qwen3-4B-Instruct on a 6 GB NVIDIA GPU, through llama.cpp's
  `llama-server`. Python decides when to probe, when to move on and when to end; the model writes
  the next sentence.
- Spoken interviews through LFM3-Audio: the interviewer speaks, and you answer by tapping to talk
  or in live mode, which ends an answer after a pause you choose.
- Plans from a job description or a stock plan, reviewed and approved before anyone is
  interviewed with them.
- Reports in which every criterion quotes what you actually said, with delivery measurements
  from the recording and playback that marks every pause.
- History across interviews, export as one HTML file with the recordings inside or as JSON, and
  deletion of any interview with its recordings.
- A per-user installer that downloads the models on first start, each pinned to an exact
  revision and checked against its SHA-256.
