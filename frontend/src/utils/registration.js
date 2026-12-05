const intents = ['learner', 'company', 'college', 'interviewer'];

export function validRegistrationIntent(value) {
  return intents.includes(value) ? value : 'learner';
}

export function registrationPath(intent) {
  return `/signup?workspace=${validRegistrationIntent(intent)}`;
}

export function nextRegistrationPath(intent) {
  const purpose = validRegistrationIntent(intent);
  return purpose === 'learner' ? '/dashboard' : `/recruitment?view=setup&kind=${purpose}`;
}
