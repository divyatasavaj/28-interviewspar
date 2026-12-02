// Demo roles can be compared in separate tabs without replacing each other's login.
export function getAuthStorage(demoMode = import.meta.env?.VITE_DEMO_MODE === 'true') {
  return demoMode ? globalThis.sessionStorage : globalThis.localStorage;
}
