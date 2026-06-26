import { useTranslation } from 'react-i18next';

interface WatchlistItem {
  symbol: string;
  name?: string;
  price: number | null;
  change: number | null;
}

interface WatchlistPanelProps {
  isDark: boolean;
  watchlist: WatchlistItem[];
  onSelectSymbol: (symbol: string) => void;
}

const PriceSkeleton = ({ isDark }: { isDark: boolean }) => (
  <div className="text-right flex flex-col items-end gap-1.5">
    <div className={`h-4 w-16 rounded animate-pulse ${isDark ? 'bg-[#2A3150]' : 'bg-gray-200'}`} />
    <div className={`h-3 w-12 rounded animate-pulse ${isDark ? 'bg-[#2A3150]' : 'bg-gray-200'}`} />
  </div>
);

const WatchlistPanel = ({ isDark, watchlist, onSelectSymbol }: WatchlistPanelProps) => {
  const { t } = useTranslation();
  return (
    <div className={`rounded-[16px] border h-full flex flex-col ${isDark ? 'bg-gradient-to-b from-[#1C2039] to-[#121626] border-[#2A3150] shadow-2xl' : 'bg-white border-gray-200 shadow-sm'}`}>
      <div className={`px-5 py-4 border-b ${isDark ? 'border-[#2A3150]' : 'border-gray-200'} flex justify-between items-center`}>
        <div className="flex items-center gap-2">
          <h2 className={`font-black tracking-wide text-lg ${isDark ? 'text-white' : 'text-gray-900'}`}>{t("Watchlist")}</h2>
          <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full ${isDark ? 'bg-blue-500/20 text-blue-400' : 'bg-blue-100 text-blue-600'}`}>
            {watchlist.length}
          </span>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar p-2">
        {watchlist.map((item, idx) => {
          const loaded = item.price !== null && item.change !== null;
          const isUp = (item.change ?? 0) > 0;
          return (
            <div
              key={idx}
              onClick={() => onSelectSymbol(item.symbol)}
              className={`flex items-center justify-between p-3 rounded-lg cursor-pointer ${isDark ? 'hover:bg-[#2A3150]/60' : 'hover:bg-gray-50'}`}
            >
              <div>
                <div className={`font-bold ${isDark ? 'text-gray-100' : 'text-gray-900'}`}>{item.symbol}</div>
                <div className={`text-xs ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>{t(item.name || "")}</div>
              </div>
              {loaded ? (
                <div className="text-right">
                  <div className={`font-bold ${isDark ? 'text-gray-100' : 'text-gray-900'}`}>{item.price}</div>
                  <div className={`text-xs font-bold ${isUp ? 'text-green-500' : 'text-red-500'}`}>
                    {isUp ? '+' : ''}{item.change}%
                  </div>
                </div>
              ) : (
                <PriceSkeleton isDark={isDark} />
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default WatchlistPanel;
