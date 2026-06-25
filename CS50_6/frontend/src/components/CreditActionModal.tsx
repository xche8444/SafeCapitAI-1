import { useTranslation } from 'react-i18next';

interface CreditActionModalProps {
  isDark: boolean;
  open: boolean;
  title: string;
  description: string;
  credits: number;
  loading?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

const CreditActionModal = ({
  isDark,
  open,
  title,
  description,
  credits,
  loading,
  onCancel,
  onConfirm,
}: CreditActionModalProps) => {
  const { t } = useTranslation();
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[110] flex items-center justify-center bg-black/50 px-4">
      <div className={`w-full max-w-md rounded-xl border p-5 shadow-2xl ${
        isDark ? 'bg-[#111827] border-[#2A3150] text-white' : 'bg-white border-gray-200 text-gray-900'
      }`}>
        <div className={`text-xs font-bold uppercase tracking-widest ${isDark ? 'text-blue-400' : 'text-blue-600'}`}>
          {t('Credit action')}
        </div>
        <h2 className="mt-2 text-xl font-black">{title}</h2>
        <p className={`mt-2 text-sm leading-relaxed ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
          {description}
        </p>
        <div className={`mt-4 rounded-lg border p-3 text-sm font-semibold ${
          isDark ? 'border-[#2A3150] bg-[#1A1F35]' : 'border-gray-200 bg-gray-50'
        }`}>
          {t('Uses')} {credits} {t(credits === 1 ? 'credit' : 'credits')}
        </div>

        <div className="mt-5 flex justify-end gap-3">
          <button
            type="button"
            onClick={onCancel}
            className={`rounded-md px-4 py-2 text-sm font-semibold ${
              isDark ? 'bg-[#1F2937] text-gray-300 hover:bg-[#273244]' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
          >
            {t('Cancel')}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={loading}
            className="rounded-md bg-blue-600 px-4 py-2 text-sm font-bold text-white transition-colors hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? t('Starting...') : t('Continue')}
          </button>
        </div>
      </div>
    </div>
  );
};

export default CreditActionModal;
