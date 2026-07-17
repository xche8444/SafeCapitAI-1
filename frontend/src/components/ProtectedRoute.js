import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const ProtectedRoute = ({ children }) => {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div style={{ 
        display: 'flex', 
        justifyContent: 'center', 
        alignItems: 'center', 
        height: '100vh',
        background: 'linear-gradient(135deg, #05070b 0%, #101319 52%, #07080a 100%)',
        color: '#ffffff'
      }}>
        <div style={{
          padding: '12px 16px',
          border: '1px solid rgba(255,255,255,0.12)',
          borderRadius: 12,
          background: 'rgba(255,255,255,0.04)',
          boxShadow: '0 18px 48px rgba(0,0,0,0.28)'
        }}>
          Loading...
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  // Check if user is trying to access dashboard but hasn't completed preferences
  if (
    (location.pathname === '/dashboard' || location.pathname === '/dashboard-redesign') &&
    (!user.preferences || !user.preferences.completed)
  ) {
    return <Navigate to="/preferences" replace />;
  }

  return children;
};

export default ProtectedRoute; 
