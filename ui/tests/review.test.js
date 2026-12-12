import { test } from 'node:test';
import assert from 'node:assert/strict';
import { reviewQuestions, excerpt, correctionGroups, initialQuestion } from '../src/lib/review.js';

const report = {
  rubric: [{ label: 'Outcome', evidence: [
    { question_id: 'b', question: 'What changed?', met: true, quote: 'Less downtime' },
    { question_id: 'c', question: 'And then?', met: false }
  ] }],
  delivery: { answers: [
    { question_id: 'b', audio: 'first.wav' },
    { question_id: 'a', audio: 'missing.wav', why: 'unavailable' }
  ] }
};

test('groups follow-ups, criteria and recordings by ID, preserving unscored questions', () => {
  const [first, second, third] = reviewQuestions(report, [
    { question_id: 'a', kind: 'question', text: 'Why?', phase: 'warm_up' },
    { question_id: 'a', kind: 'answer', text: 'Interest' },
    { question_id: 'b', kind: 'question', text: 'What changed?' },
    { question_id: 'b', kind: 'answer', text: 'I added checks', audio: 'first.wav' },
    { question_id: 'b', kind: 'reply', text: 'And the outcome?' },
    { question_id: 'b', kind: 'answer', text: 'Less down time', corrected: 'Less downtime.', audio: 'second.wav' }
  ]);
  assert.equal(first.phase, 'Warm up');
  assert.equal(first.criteria.length, 0);
  assert.equal(first.recordings.length, 0);
  assert.equal(excerpt(first).text, 'Interest');
  assert.equal(second.recordings.length, 1);
  assert.equal(second.lines.length, 3);
  assert.deepEqual(excerpt(second), { text: 'Less downtime', audio: 'second.wav' });
  assert.equal(third.criteria[0].met, false);
});

test('keeps legacy evidence without associating an unrelated clip or inventing a quote', () => {
  const [second, third] = reviewQuestions(report);
  assert.equal(second.text, 'What changed?');
  assert.equal(excerpt(second).audio, undefined);
  assert.equal(excerpt(third).text, undefined);
  assert.deepEqual(reviewQuestions({}), []);
});

test('matches spoken evidence across punctuation changes without guessing a recording', () => {
  const lines = [{ kind: 'answer', text: 'Yes, less downtime.', audio: 'one.wav' }];
  assert.equal(excerpt({ lines, criteria: [{ quote: 'Yes less downtime' }] }).audio, 'one.wav');
  assert.equal(excerpt({ lines, criteria: [{ quote: 'It was cheaper' }] }).audio, undefined);
});

test('keeps follow-ups and editable answers with their original question', () => {
  const answers = [
    { question_id: 'a', question: 'Why?', index: 0, text: 'Timing' },
    { question_id: 'a', question: 'Why?', index: 1, text: 'A week' },
    { question_id: 'b', question: 'And then?', index: 0, text: 'Release' }
  ];
  const [first, second] = correctionGroups(answers, [
    { kind: 'question', question_id: 'a', phase: 'warmup' },
    { kind: 'reply', question_id: 'a', text: 'How long?' },
    { kind: 'reply', question_id: 'b', text: 'Thank you' }
  ]);
  assert.equal(first.phase, 'Warm-up');
  assert.deepEqual(first.prompts, ['How long?']);
  first.answers[1].text = 'Two weeks';
  assert.equal(answers[1].text, 'Two weeks');
  assert.equal(second.answers[0].text, 'Release');
});

test('opens on scored evidence when available and keeps unscored warm-ups accessible', () => {
  const questions = reviewQuestions(report, [
    { kind: 'question', question_id: 'a', phase: 'warmup', text: 'Why?' },
    { kind: 'question', question_id: 'c', text: 'And then?' },
    { kind: 'question', question_id: 'b', text: 'What changed?' }
  ]);
  assert.equal(initialQuestion(questions), 2);
  assert.equal(initialQuestion(questions.slice(0, 2)), 1);
  assert.equal(initialQuestion(questions.slice(0, 1)), 0);
  assert.equal(initialQuestion([]), 0);
});
