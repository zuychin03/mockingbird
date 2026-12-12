export const live = $state({ on: false, question: 0, total: 0, reportId: null, mode: null });

export async function sync() {
  try {
    const res = await fetch('/api/session');
    if (!res.ok) {
      // 404 is the ordinary answer when no session has been started.
      set(null);
      return;
    }
    set(await res.json());
  } catch {
    set(null);
  }
}

export function set(session) {
  live.on = !!session && !session.done;
  live.question = session?.question_number ?? 0;
  live.total = session?.question_total ?? 0;
}
