interface UpgradeModalProps {
  isDark: boolean;
  open: boolean;
  loading?: boolean;
  onClose: () => void;
  onStartProDemo: () => void;
  primaryLabel?: string;
}

const UpgradeModal = ({ isDark, open, loading, onClose, onStartProDemo, primaryLabel = 'Start Pro demo' }: UpgradeModalProps) => {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 px-4">
      <div className={`w-full max-w-xl rounded-xl border p-6 shadow-2xl ${
        isDark ? 'bg-[#111827] border-[#2A3150] text-white' : 'bg-white border-gray-200 text-gray-900'
      }`}>
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className={`text-xs font-bold uppercase tracking-widest ${isDark ? 'text-blue-400' : 'text-blue-600'}`}>
              Safeguard Pro
            </div>
            <h2 className="mt-2 text-2xl font-black">$19.99/month</h2>
            <p className={`mt-2 text-sm ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
              Unlock core modules, monthly free analysis rights, and credit-based deep intelligence.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className={`rounded-md px-2 py-1 text-sm ${isDark ? 'text-gray-400 hover:bg-[#1F2937]' : 'text-gray-500 hover:bg-gray-100'}`}
          >
            Close
          </button>
        </div>

        <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          {[
            'Dashboard, News, Social, Macro and Portfolio',
            '3 free Technical Analyses per month',
            '3 free Balance Sheet Analyses per month',
            'Credit packages for heavier AI reasoning',
          ].map((item) => (
            <div key={item} className={`rounded-lg border p-3 ${isDark ? 'border-[#2A3150] bg-[#1A1F35]' : 'border-gray-200 bg-gray-50'}`}>
              {item}
            </div>
          ))}
        </div>

        <div className="mt-6 flex flex-col sm:flex-row gap-3 sm:justify-end">
          <button
            type="button"
            onClick={onClose}
            className={`rounded-md px-4 py-2 text-sm font-semibold ${
              isDark ? 'bg-[#1F2937] text-gray-300 hover:bg-[#273244]' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
          >
            Maybe later
          </button>
          <button
            type="button"
            onClick={onStartProDemo}
            disabled={loading}
            className="rounded-md bg-blue-600 px-4 py-2 text-sm font-bold text-white transition-colors hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? 'Upgrading...' : primaryLabel}
          </button>
        </div>
      </div>
    </div>
  );
};

export default UpgradeModal;
