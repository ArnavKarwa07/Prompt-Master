"use client";

import { Component, ReactNode } from "react";
import { AlertTriangle, RefreshCw, Home } from "lucide-react";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallback?: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
    console.error("ErrorBoundary caught an error:", error, errorInfo);
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null });
  };

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback;
      }

      return (
        <div className="min-h-svh flex items-center justify-center bg-[#dceeff] p-4 sm:p-6">
          <div className="slush-card-lg bg-white border border-black rounded-[28px] p-8 sm:p-10 max-w-md w-full space-y-6 text-center">
            <div className="flex justify-center">
              <div className="w-16 h-16 rounded-full bg-[#fb4903] border border-black flex items-center justify-center">
                <AlertTriangle
                  className="h-8 w-8 text-black"
                  aria-hidden="true"
                />
              </div>
            </div>

            <div className="space-y-2">
              <h2 className="text-2xl font-bold tracking-tight text-black">
                Something went wrong
              </h2>
              <p className="text-base text-black/75 leading-relaxed">
                We hit an unexpected error on this screen. Try again or return
                to the home page.
              </p>
            </div>

            {process.env.NODE_ENV === "development" && this.state.error && (
              <div className="p-4 bg-[#e9e9e9] border border-black rounded-[20px] text-left overflow-x-auto">
                <p className="text-xs font-mono text-black break-words">
                  {this.state.error.toString()}
                </p>
              </div>
            )}

            <div className="flex flex-col sm:flex-row gap-3">
              <button
                type="button"
                onClick={this.handleReset}
                className="slush-ghost flex-1 min-h-[44px] inline-flex items-center justify-center gap-2 rounded-full border border-black bg-white px-5 py-2.5 text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors cursor-pointer"
              >
                <RefreshCw className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Try Again</span>
              </button>
              <button
                type="button"
                onClick={() => (window.location.href = "/")}
                className="slush-cta flex-1 min-h-[44px] inline-flex items-center justify-center gap-2 rounded-full border border-black bg-black px-5 py-2.5 text-sm font-semibold text-white hover:bg-black/85 transition-colors cursor-pointer"
              >
                <Home className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Go Home</span>
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
