import { Component, type ErrorInfo, type ReactNode } from "react";

export interface ErrorBoundaryProps {
  children: ReactNode;
  /** Shown in place of the children after they throw while rendering. */
  fallback: ReactNode;
  /** Called once per failure, e.g. to close a dialog and show a toast. */
  onError?: (error: Error) => void;
  /** A new value clears the failure and renders the children again (the route, an open flag). */
  resetKey?: unknown;
}

interface State {
  failed: boolean;
}

/**
 * Keeps one part of the UI failing on its own. Without a boundary, an error while rendering
 * unmounts the whole React tree and the desktop goes black.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, State> {
  override state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("HeliOS UI: a component failed to render", error, info.componentStack);
    this.props.onError?.(error);
  }

  override componentDidUpdate(previous: ErrorBoundaryProps): void {
    if (this.state.failed && previous.resetKey !== this.props.resetKey) {
      this.setState({ failed: false });
    }
  }

  override render(): ReactNode {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}
