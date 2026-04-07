import { createRoot } from "react-dom/client";
import React from "react";
import App from "./App.tsx";
import "./index.css";

// Error Boundary for UI Crashes
class ErrorBoundary extends React.Component<{children: React.ReactNode}, {hasError: boolean, error: Error | null}> {
  constructor(props: any) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, error };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={{ 
          padding: '40px', 
          fontFamily: 'system-ui', 
          backgroundColor: '#fff', 
          color: '#e11d48',
          minHeight: '100vh',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center'
        }}>
          <h1 style={{ fontSize: '24px', fontWeight: '900', marginBottom: '10px' }}>UI BOOTSTRAP FAILURE</h1>
          <p style={{ fontSize: '14px', color: '#64748b', maxWidth: '600px', textAlign: 'center' }}>
            The dashboard encountered a runtime exception. This usually happens when the backend sends unexpected data formats.
          </p>
          <pre style={{ 
            marginTop: '20px', 
            padding: '20px', 
            background: '#f8fafc', 
            borderRadius: '12px', 
            fontSize: '12px',
            border: '1px solid #e2e8f0',
            color: '#1e293b'
          }}>
            {this.state.error?.toString()}
          </pre>
          <button 
            onClick={() => window.location.reload()}
            style={{ 
              marginTop: '30px', 
              padding: '10px 20px', 
              background: '#2563eb', 
              color: '#fff', 
              border: 'none', 
              borderRadius: '8px',
              fontWeight: 'bold',
              cursor: 'pointer'
            }}
          >
            Retry Connection
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

const rootElement = document.getElementById("root");
if (rootElement) {
  createRoot(rootElement).render(
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  );
}
