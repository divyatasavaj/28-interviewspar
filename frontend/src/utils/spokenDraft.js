const prefix = 'interviewspar-spoken-draft:';
const languages = new Set(['en-IN', 'en-US', 'en-GB']);
const validIdentity = (sessionId, questionId) => typeof sessionId === 'string' && Boolean(sessionId)
  && typeof questionId === 'string' && Boolean(questionId);

export function readSpokenDraft(sessionId, questionId) {
  if (!validIdentity(sessionId, questionId)) return null;
  try {
    const draft = JSON.parse(sessionStorage.getItem(prefix + sessionId));
    if (draft?.questionId !== questionId || typeof draft.transcript !== 'string' || !draft.transcript.trim()
      || !languages.has(draft.language)) return null;
    return {transcript:draft.transcript.slice(0, 12000), language:draft.language};
  } catch {
    return null;
  }
}

export function writeSpokenDraft(sessionId, questionId, transcript, language) {
  if (!validIdentity(sessionId, questionId) || typeof transcript !== 'string' || !transcript.trim()
    || !languages.has(language)) return;
  try {
    sessionStorage.setItem(prefix + sessionId, JSON.stringify({questionId, transcript:transcript.slice(0, 12000), language}));
  } catch {
    // A transcript can still be reviewed and submitted when browser storage is blocked.
  }
}

export function clearSpokenDraft(sessionId) {
  if (typeof sessionId !== 'string' || !sessionId) return;
  try {
    sessionStorage.removeItem(prefix + sessionId);
  } catch {
    // Storage is optional for interview practice.
  }
}

export function clearAllSpokenDrafts() {
  try {
    Object.keys(sessionStorage).filter(key => key.startsWith(prefix))
      .forEach(key => sessionStorage.removeItem(key));
  } catch {
    // Storage is optional for interview practice.
  }
}
