export function phaseLabel(phase) {
  if (phase === 'warmup') return 'Warm-up';
  return (phase || '').replaceAll('_', ' ').replace(/^./, c => c.toUpperCase());
}

export function correctionGroups(answers, lines = []) {
  const groups = new Map();
  for (const answer of answers) {
    const id = answer.question_id;
    if (!groups.has(id)) {
      groups.set(id, { id, text: answer.question, answers: [], prompts: [] });
    }
    groups.get(id).answers.push(answer);
  }
  for (const line of lines) {
    const group = groups.get(line.question_id);
    if (!group) continue;
    if (line.kind === 'question') group.phase = phaseLabel(line.phase);
    if (line.kind === 'reply') group.prompts.push(line.text);
  }
  return [...groups.values()];
}

// Transcript order includes warm-ups and follow-ups which the rubric can omit.
export function reviewQuestions(report, lines = []) {
  const questions = new Map();
  function ensure(id, text) {
    if (!questions.has(id)) {
      questions.set(id, { id, text, phase: '', lines: [], criteria: [], recordings: [] });
    }
    const question = questions.get(id);
    question.text ||= text;
    return question;
  }

  for (const line of lines) {
    if (line.kind !== 'question' || !line.question_id) continue;
    const question = ensure(line.question_id, line.text);
    question.phase = phaseLabel(line.phase);
    question.duty = line.duty;
  }
  for (const criterion of report.rubric ?? []) {
    for (const item of criterion.evidence ?? []) {
      if (!item.question_id) continue;
      ensure(item.question_id, item.question).criteria.push({
        label: criterion.label || criterion.name.replaceAll('_', ' '),
        description: criterion.description,
        met: item.met,
        quote: item.quote?.trim()
      });
    }
  }
  for (const line of lines) {
    if (line.kind !== 'question') questions.get(line.question_id)?.lines.push(line);
  }
  for (const answer of report.delivery?.answers ?? []) {
    if (answer.audio && !answer.why) questions.get(answer.question_id)?.recordings.push(answer);
  }
  return [...questions.values()];
}

export function initialQuestion(questions) {
  const withQuote = questions.findIndex(q => q.criteria.some(c => c.quote));
  if (withQuote >= 0) return withQuote;
  return Math.max(0, questions.findIndex(q => q.criteria.length));
}

export function excerpt(question) {
  const answers = question.lines.filter(line => line.kind === 'answer');
  const quote = question.criteria.find(c => c.quote)?.quote;
  const normalise = text => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  const answer = quote
    ? answers.find(line => (line.corrected ?? line.text).includes(quote))
      ?? answers.find(line => normalise(quote) && normalise(line.corrected ?? line.text).includes(normalise(quote)))
    : answers[0];
  return { text: quote || answer?.corrected || answer?.text, audio: answer?.audio };
}
