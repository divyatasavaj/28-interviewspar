const prefix = 'interviewspar-timer:';

export function timerSnapshot(value, now = Date.now()) {
  const elapsed = Number.isFinite(value?.elapsed) && value.elapsed >= 0 ? value.elapsed : 0;
  const since = Number.isFinite(value?.since) && value.since <= now ? value.since : null;
  return {
    elapsed: Math.min(86400000, elapsed + (since === null ? 0 : now - since)),
    since: null,
    extra: Number.isFinite(value?.extra) && value.extra >= 0 ? Math.min(value.extra, 3600000) : 0,
  };
}

export function readInterviewTimer(sessionId) {
  try {
    return timerSnapshot(JSON.parse(sessionStorage.getItem(prefix + sessionId)));
  } catch {
    return timerSnapshot(null);
  }
}

export function writeInterviewTimer(sessionId, value) {
  try {
    sessionStorage.setItem(prefix + sessionId, JSON.stringify(value));
  } catch {
    // Timing remains available for this visit when storage is restricted.
  }
}
