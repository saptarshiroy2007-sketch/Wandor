import { Component, ReactNode } from 'react';

/** Last line of defence: a render error in any page shows a recoverable screen instead of a
 *  blank white page (which is what React does with an uncaught render error). */
export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    console.error('Wandor render error:', error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', minHeight: '100vh', padding: 24, textAlign: 'center' }}>
        <h1>Something went wrong</h1>
        <p>This screen hit an unexpected problem. Your data is safe.</p>
        <button onClick={() => { window.location.href = '/'; }}>Reload Wandor</button>
      </div>
    );
  }
}
