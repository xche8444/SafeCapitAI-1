import type { ButtonHTMLAttributes, ReactNode } from 'react';

interface PremiumActionButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  isDark: boolean;
  size?: 'sm' | 'md';
}

const PremiumActionButton = ({
  children,
  isDark,
  size = 'md',
  className = '',
  ...props
}: PremiumActionButtonProps) => {
  const sizeClass = size === 'sm'
    ? 'px-3 py-1.5 text-xs'
    : 'px-4 py-2 text-sm';
  const tone = isDark
    ? 'border-cyan-300/35 bg-slate-800/80 text-cyan-50 shadow-[inset_0_1px_0_rgba(255,255,255,0.12),0_0_0_1px_rgba(34,211,238,0.06)] hover:border-cyan-300/55 hover:bg-slate-700/80 hover:text-white'
    : 'border-slate-300 bg-white text-slate-900 shadow-sm hover:border-slate-500 hover:bg-slate-50';

  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center rounded-md border font-semibold tracking-wide transition-colors disabled:opacity-45 ${sizeClass} ${tone} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
};

export default PremiumActionButton;
