interface ProMetricLockProps {
  isDark: boolean;
  label: string;
  onUpgrade: () => void;
}

const ProMetricLock = ({ isDark, label, onUpgrade }: ProMetricLockProps) => {
  const panel = isDark
    ? 'bg-[#1A2035] border-[#2A3150] text-gray-300'
    : 'bg-gradient-to-r from-blue-50 to-white border-blue-100 text-gray-700';
  const muted = isDark ? 'text-gray-500' : 'text-gray-500';
  const line = isDark ? 'bg-[#2A3150]' : 'bg-gray-200';

  return (
    <div className={`${panel} border rounded-xl p-5 mb-5 shadow-lg relative overflow-hidden`}>
      <div className={`${muted} text-xs font-bold tracking-widest mb-1`}>{label}</div>
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="text-2xl font-black">Pro insight</div>
          <div className={`mt-1 text-xs ${muted}`}>Upgrade to unlock scores and sentiment gauges.</div>
        </div>
        <button
          type="button"
          onClick={onUpgrade}
          className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-bold text-white transition-colors hover:bg-blue-700"
        >
          Upgrade
        </button>
      </div>
      <div className="mt-5">
        <div className={`h-1.5 rounded-full ${line}`} />
        <div className="mt-3 flex justify-between">
          <span className={`h-2 w-14 rounded ${line}`} />
          <span className={`h-2 w-14 rounded ${line}`} />
          <span className={`h-2 w-14 rounded ${line}`} />
        </div>
      </div>
    </div>
  );
};

export default ProMetricLock;
