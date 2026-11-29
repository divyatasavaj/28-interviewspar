import {Component, Suspense} from 'react';
import {useLocation} from 'react-router-dom';

export class RouteErrorBoundary extends Component {
  state = {failed: false};
  static getDerivedStateFromError() { return {failed: true}; }
  render() {
    if (this.state.failed) return <main className="workspace-page" aria-labelledby="screen-error">
      <h1 id="screen-error">This screen could not load.</h1>
      <p>Check your connection, then reload to get the latest version.</p>
      <button type="button" className="spar-button" onClick={() => window.location.reload()}>Reload screen</button>
      <p><a href="/">Go to home</a></p>
    </main>;
    return this.props.children;
  }
}

export default function RouteScreen({children}) {
  const location = useLocation();
  return <RouteErrorBoundary key={location.pathname}>
    <Suspense fallback={<main className="workspace-page" aria-busy="true"><p role="status">Loading screen…</p></main>}>
      {children}
    </Suspense>
  </RouteErrorBoundary>;
}
