import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';

const OPTIONS = [
  { key: 'guided', label: 'Guided', path: '/landing-chat' },
  { key: 'smart', label: 'Smart Copilot', path: '/landing-chat-smart' },
];

export default function LandingModeSwitch({ active = 'guided', className = '' }) {
  const navigate = useNavigate();
  const { user } = useAuth();

  return (
    <div className={`inline-flex items-center gap-1 rounded-full border border-white/10 bg-black/30 p-1 backdrop-blur ${className}`}>
      {OPTIONS.map((option) => {
        const classNameValue = `rounded-full px-3 py-1.5 text-xs font-semibold transition ${
          active === option.key
            ? 'bg-white text-black shadow-[0_8px_24px_rgba(255,255,255,0.16)]'
            : 'text-white/70 hover:bg-white/10 hover:text-white'
        }`;
        if (option.key === 'smart' && !user) {
          return (
            <button
              key={option.key}
              type="button"
              onClick={() => navigate('/login')}
              className={classNameValue}
            >
              {option.label}
            </button>
          );
        }
        return (
          <Link
            key={option.key}
            to={option.path}
            className={classNameValue}
          >
            {option.label}
          </Link>
        );
      })}
    </div>
  );
}
