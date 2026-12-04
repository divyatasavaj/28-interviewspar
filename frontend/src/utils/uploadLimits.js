export function parseResumeMaxMegabytes(value) {
  if (typeof value !== 'string' || !/^\d+$/.test(value.trim())) return 10;
  const megabytes = Number(value);
  return Number.isInteger(megabytes) && megabytes >= 1 && megabytes <= 10 ? megabytes : 10;
}

export const resumeMaxMegabytes = parseResumeMaxMegabytes(import.meta.env?.VITE_RESUME_MAX_MB);
export const resumeMaxBytes = resumeMaxMegabytes * 1024 * 1024;
