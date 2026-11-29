import { Link } from 'react-router-dom';

export default function PolicyLinks() {
  return <nav aria-label="Policies" className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-gray-600">
    <Link className="hover:underline" to="/terms">Terms</Link>
    <Link className="hover:underline" to="/privacy">Privacy</Link>
    <Link className="hover:underline" to="/contact">Contact</Link>
  </nav>;
}
