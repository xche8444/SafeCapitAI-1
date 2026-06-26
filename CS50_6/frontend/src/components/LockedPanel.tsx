interface LockedPanelProps {
  isDark: boolean;
  title: string;
  description: string;
  ctaLabel?: string;
  onUpgrade: () => void;
  compact?: boolean;
}

const LockedPanel = ({ isDark, title, description, ctaLabel = 'Upgrade to Pro', onUpgrade, compact = false }: LockedPanelProps) => {
  const surface = isDark
    ? 'bg-[#141A2D] border-[#2A3150]/60 text-gray-200'
    : 'bg-white border-gray-200 text-gray-900 shadow-sm';
  const muted = isDark ? 'text-gray-400' : 'text-gray-500';
  const preview = isDark
    ? 'bg-[#1A1F35] border-[#2A3150]/50'
    : 'bg-gray-50 border-gray-200';

  return (
    <div className={`${surface} border rounded-lg p-5 h-full`}>
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <div className={`text-xs font-bold tracking-widest uppercase ${muted}`}>Locked module</div>
          <h3 className="mt-1 text-lg font-black">{title}</h3>
          <p className={`mt-2 text-sm max-w-2xl ${muted}`}>{description}</p>
        </div>
        <button
          type="button"
          onClick={onUpgrade}
          className="rounded-md bg-blue-600 px-4 py-2 text-sm font-bold text-white transition-colors hover:bg-blue-700"
        >
          {ctaLabel}
        </button>
      </div>
      <div className={`mt-5 grid grid-cols-1 ${compact ? '' : 'md:grid-cols-3'} gap-3 opacity-80`}>
        {['Technical context', 'AI reasoning', 'Fresh analysis'].map((label) => (
          <div key={label} className={`${preview} border rounded-lg p-4`}>
            <div className={`h-2 w-20 rounded ${isDark ? 'bg-gray-700' : 'bg-gray-200'}`} />
            <div className={`mt-4 h-8 rounded ${isDark ? 'bg-gray-800' : 'bg-gray-100'}`} />
            <div className={`mt-3 text-xs font-semibold ${muted}`}>{label}</div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default LockedPanel;
