import { Component } from "react";

export default class ErrorBoundary extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) { return { error }; }
  componentDidCatch(error, info) { console.error("UI error:", error, info); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="center-screen" style={{ flexDirection: "column", gap: 12 }}>
        <h2>Something went wrong</h2>
        <p className="muted">{String(this.state.error.message || this.state.error)}</p>
        <button className="btn btn-primary" onClick={() => (window.location.href = "/")}>Reload app</button>
      </div>
    );
  }
}
