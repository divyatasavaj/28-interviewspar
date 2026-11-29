import { useEffect, useState } from 'react';
import { getPolicies } from '../api/auth';

export function usePublicPolicies() {
  const [data, setData] = useState(null), [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    getPolicies().then(value => { if (active) { setData(value); setError(''); } })
      .catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [attempt]);
  return { data, error, retry: () => setAttempt(value => value + 1) };
}
