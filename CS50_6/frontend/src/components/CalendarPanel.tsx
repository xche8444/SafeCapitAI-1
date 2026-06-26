import { useEffect, useMemo, useState } from 'react';
import DashboardCard from './DashboardCard';
import { useTranslation } from 'react-i18next';
import { translateEventTitle } from './calendarTranslations';
import {
  fetchFinancialEventsCalendar,
  type EarningsEvent,
  type EconomicEvent,
} from '../services/api';


type FilterType = 'all' | 'earnings' | 'economic';

interface MonthGridDay {
  ymd: string; // YYYY-MM-DD in local time
  date: Date; // local midnight
  dayNum: number;
  inCurrentMonth: boolean;
  hasEarnings: boolean;
  hasEconomic: boolean;
}

const pad2 = (n: number) => String(n).padStart(2, '0');

const ymdFromLocalDate = (date: Date) => {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
};

// Parse "YYYY-MM-DD" as local midnight (never via UTC/ISO conversion).
const parseYMDToLocalDate = (ymd: string): Date | null => {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(ymd);
  if (!match) return null;

  const year = Number(match[1]);
  const month = Number(match[2]); // 1-12
  const day = Number(match[3]);

  const date = new Date(year, month - 1, day, 0, 0, 0, 0);
  // Validate (Date will normalize invalid inputs).
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null;

  return date;
};

const normalizeTicker = (ticker: string) => {
  if (!ticker) return '';
  // Normalize whitespace/case and strip non-ticker characters (keeps A-Z, 0-9, '.' and '-' for cases like "BRK-B").
  return ticker.trim().toUpperCase().replace(/[^A-Z0-9.\-]/g, '');
};

const formatEpsEstimate = (eps: number) => {
  if (typeof eps !== 'number' || Number.isNaN(eps)) return String(eps ?? '');
  return eps.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
};

/* Unused — disabled to unblock build (TS noUnusedLocals). Remove in Phase 1 cleanup.
const formatMetricValue = (value?: number | string | null, options?: Intl.NumberFormatOptions) => {
  if (value === null || value === undefined || value === '') return 'N/A';

  if (typeof value === 'number') {
    if (Number.isNaN(value)) return 'N/A';
    return value.toLocaleString('en-US', options);
  }

  return value;
};

const formatLargeNumber = (value?: number | null) => {
  if (value === null || value === undefined || Number.isNaN(value)) return 'N/A';

  if (Math.abs(value) >= 1_000_000_000_000) {
    return `$${(value / 1_000_000_000_000).toFixed(2)}T`;
  }

  if (Math.abs(value) >= 1_000_000_000) {
    return `$${(value / 1_000_000_000).toFixed(2)}B`;
  }

  if (Math.abs(value) >= 1_000_000) {
    return `$${(value / 1_000_000).toFixed(2)}M`;
  }

  return `$${value.toLocaleString('en-US')}`;
};

const formatPercentMetric = (value?: number | null) => {
  if (value === null || value === undefined || Number.isNaN(value)) return 'N/A';
  return `${(value * 100).toFixed(2)}%`;
};
*/

const openEventSearch = (query: string) => {
  const trimmed = query.trim();
  if (!trimmed) return;
  window.open(
    `https://www.google.com/search?q=${encodeURIComponent(trimmed)}`,
    '_blank',
    'noopener,noreferrer'
  );
};

const getEconomicEventSearchQuery = (event: EconomicEvent) => {
  return `${event.title} ${event.country} ${event.event_date} economic event`;
};

const getEarningsEventSearchQuery = (event: EarningsEvent) => {
  return `${event.symbol} earnings ${event.report_date}`;
};



const specialRegionNameMap: Record<string, string> = {
  EU: 'European Union',
  HK: 'Hong Kong',
  WW: 'Worldwide',
};

const getCountryName = (country?: string, lang: string = 'en') => {
  const regionDisplayNames = new Intl.DisplayNames([lang], { type: 'region' });
  if (!country) return 'Unknown country';

  const normalized = country.trim().toUpperCase();

  if (specialRegionNameMap[normalized]) {
    return specialRegionNameMap[normalized];
  }

  return regionDisplayNames.of(normalized) || country;
};



const getEarningsTitle = (earning: EarningsEvent) => {
  const symbol = normalizeTicker(earning.symbol);
  const companyName = (earning.company_name || '').trim();

  if (!companyName || normalizeTicker(companyName) === symbol) {
    return symbol;
  }

  return `${symbol} - ${companyName}`;
};

interface CalendarPanelProps { isDark: boolean; selectedSymbol: string; }

const CalendarPanel = ({ isDark, selectedSymbol }: CalendarPanelProps) => {
  const { t, i18n } = useTranslation();
  const [earnings, setEarnings] = useState<EarningsEvent[]>([]);
  const [economic, setEconomic] = useState<EconomicEvent[]>([]);
  const today = useMemo(() => new Date(), []);
  const [calendarMonth, setCalendarMonth] = useState<number>(() => today.getMonth()); // 0-11
  const [calendarYear, setCalendarYear] = useState<number>(() => today.getFullYear());
  const [selectedDate, setSelectedDate] = useState<string>(() => ymdFromLocalDate(new Date()));
  const [activeFilter, setActiveFilter] = useState<FilterType>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const panelTitle = t('Calendar');


  const earningsDatesSet = useMemo(() => new Set(earnings.map((e) => e.report_date)), [earnings]);
  const economicDatesSet = useMemo(() => new Set(economic.map((e) => e.event_date)), [economic]);

  useEffect(() => {
    const loadEvents = async () => {
      try {
        setLoading(true);
        const symbol = normalizeTicker(selectedSymbol);



        //const data = await fetchFinancialEventsCalendar(symbol);

        const month = calendarMonth + 1;
        const paddedMonth = String(month).padStart(2, '0');
        const fromDate = `${calendarYear}-${paddedMonth}-01`;
        const lastDay = new Date(calendarYear, calendarMonth + 1, 0).getDate();
        const toDate = `${calendarYear}-${paddedMonth}-${String(lastDay).padStart(2, '0')}`;
        
        const data = await fetchFinancialEventsCalendar(symbol, fromDate, toDate);






        setEarnings(data.earnings || []);
        setEconomic(data.economic || []);
      } catch (err) {
        setError('Failed to load financial events');
        console.error('Error loading events:', err);
      } finally {
        setLoading(false);
      }
    };

    loadEvents();
  }, [selectedSymbol, calendarMonth, calendarYear]);
  

  const formatDate = (dateStr: string) => {
    const d = parseYMDToLocalDate(dateStr);
    if (!d) return dateStr;
    return d.toLocaleDateString(i18n.language, { month: 'short', day: 'numeric', year: 'numeric' });
  };

  const getImportanceBadgeColor = (importance: string) => {
    switch (importance?.toLowerCase()) {
      case 'high':
        return isDark ? 'bg-red-900/30 text-red-400' : 'bg-red-100 text-red-800';
      case 'medium':
        return isDark ? 'bg-yellow-900/30 text-yellow-400' : 'bg-yellow-100 text-yellow-800';
      case 'low':
        return isDark ? 'bg-green-900/30 text-green-400' : 'bg-green-100 text-green-800';
      default:
        return isDark ? 'bg-gray-900/30 text-gray-400' : 'bg-gray-100 text-gray-800';
    }
  };

  const monthGrid = useMemo(() => {
    const monthStart = new Date(calendarYear, calendarMonth, 1, 0, 0, 0, 0);

    // Start grid on Sunday of the week containing the 1st.
    const gridStart = new Date(calendarYear, calendarMonth, 1 - monthStart.getDay(), 0, 0, 0, 0);

    const weekdayHeaders = [t('Sun'), t('Mon'), t('Tue'), t('Wed'), t('Thu'), t('Fri'), t('Sat')];
    const gridDays: MonthGridDay[] = [];

    for (let i = 0; i < 42; i++) {
      const date = new Date(gridStart);
      date.setDate(gridStart.getDate() + i);
      const ymd = ymdFromLocalDate(date);

      gridDays.push({
        ymd,
        date,
        dayNum: date.getDate(),
        inCurrentMonth: date.getMonth() === calendarMonth,
        hasEarnings: earningsDatesSet.has(ymd),
        hasEconomic: economicDatesSet.has(ymd),
      });
    }

    const monthTitle = monthStart.toLocaleDateString(i18n.language, { month: 'long', year: 'numeric' });
    return { monthTitle, weekdayHeaders, gridDays };
  }, [calendarMonth, calendarYear, earningsDatesSet, economicDatesSet, t, i18n.language]);

  const monthOptions = useMemo(
    () => [
      { value: 0, label: t('Jan') },
      { value: 1, label: t('Feb') },
      { value: 2, label: t('Mar') },
      { value: 3, label: t('Apr') },
      { value: 4, label: t('May') },
      { value: 5, label: t('Jun') },
      { value: 6, label: t('Jul') },
      { value: 7, label: t('Aug') },
      { value: 8, label: t('Sep') },
      { value: 9, label: t('Oct') },
      { value: 10, label: t('Nov') },
      { value: 11, label: t('Dec') },
    ],
    [t]
  );

  const yearOptions = useMemo(() => {
    const currentYear = today.getFullYear();
    const range = 5;
    return Array.from({ length: range }, (_, idx) => currentYear - Math.floor(range / 2) + idx);
  }, [today]);



  // Selected date details should match the clicked cell exactly.
  const { earnings: dayEarnings, economic: dayEconomic } = useMemo(() => {
    return {
      earnings: earnings.filter((e) => e.report_date === selectedDate),
      economic: economic.filter((e) => e.event_date === selectedDate),
    };
  }, [earnings, economic, selectedDate]);




  if (loading) {
    return (
      <DashboardCard title={panelTitle} isDark={isDark}>
        <div className={`flex items-center justify-center h-32 ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
          <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-current"></div>
        </div>
      </DashboardCard>
    );
  }

  if (error) {
    return (
      <DashboardCard title={panelTitle} isDark={isDark}>
        <div className={`flex items-center justify-center h-32 ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
          <p className="text-sm">{error}</p>
        </div>
      </DashboardCard>
    );
  }

  return (
    <DashboardCard title={panelTitle} isDark={isDark}>
      <div className="space-y-4">
        {/* Filter Buttons */}
        <div className="flex gap-2">
          {(['all', 'economic', 'earnings'] as FilterType[]).map((filter) => (
            <button
              key={filter}
              onClick={() => setActiveFilter(filter)}
              className={`px-3 py-1 text-xs font-medium rounded-md transition-colors ${
                activeFilter === filter
                  ? isDark
                    ? 'bg-blue-600 text-white'
                    : 'bg-blue-500 text-white'
                  : isDark
                    ? 'bg-[#2A3150]/60 text-gray-300 hover:bg-[#2A3150]/80'
                    : 'bg-gray-200 text-gray-700 hover:bg-gray-300'
              }`}
            >
              <span className="flex items-center gap-2">
                {(filter === 'all' || filter === 'economic') && (
                  <span className="w-1.5 h-1.5 rounded-full bg-blue-400" />
                )}
                {(filter === 'all' || filter === 'earnings') && (
                  <span className="w-1.5 h-1.5 rounded-full bg-yellow-400" />
                )}
                <span>{t(filter === 'all' ? 'All' : filter === 'economic' ? 'Economic' : 'Earnings')}</span>
              </span>
            </button>
          ))}
        </div>

        {/* Compact Monthly Calendar Grid */}
        <div className={`p-3 rounded-lg border ${isDark ? 'bg-[#1A1F2E] border-[#2A3150]/60' : 'bg-white border-gray-200'}`}>
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-2">
              <div className={`text-xs font-semibold ${isDark ? 'text-gray-200' : 'text-gray-700'}`}>
                {monthGrid.monthTitle}
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={calendarMonth}
                  onChange={(e) => {
                    const newMonth = Number(e.target.value);
                    setCalendarMonth(newMonth);
                    setSelectedDate(ymdFromLocalDate(new Date(calendarYear, newMonth, 1)));
                  }}
                  className={`text-[11px] px-2 py-1 rounded border outline-none ${
                    isDark
                      ? 'bg-[#0F1419] border-[#2A3150]/60 text-gray-200'
                      : 'bg-white border-gray-200 text-gray-700'
                  }`}
                >
                  {monthOptions.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
                <select
                  value={calendarYear}
                  onChange={(e) => {
                    const newYear = Number(e.target.value);
                    setCalendarYear(newYear);
                    setSelectedDate(ymdFromLocalDate(new Date(newYear, calendarMonth, 1)));
                  }}
                  className={`text-[11px] px-2 py-1 rounded border outline-none ${
                    isDark
                      ? 'bg-[#0F1419] border-[#2A3150]/60 text-gray-200'
                      : 'bg-white border-gray-200 text-gray-700'
                  }`}
                >
                  {yearOptions.map((y) => (
                    <option key={y} value={y}>
                      {y}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => {
                    const now = new Date();
                    setCalendarMonth(now.getMonth());
                    setCalendarYear(now.getFullYear());
                    setSelectedDate(ymdFromLocalDate(now));
                  }}
                    
                  className={`text-[11px] px-2 py-1 rounded border transition-colors ${
                    isDark
                      ? 'bg-[#0F1419] border-[#2A3150]/60 text-gray-200 hover:bg-[#2A3150]/50'
                      : 'bg-white border-gray-200 text-gray-700 hover:bg-gray-50'
                  }`}
                >
                  Today
                </button>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-7 gap-1 mb-2 text-[10px] font-semibold">
            {monthGrid.weekdayHeaders.map((h) => (
              <div key={h} className={isDark ? 'text-gray-400' : 'text-gray-500'}>
                {h}
              </div>
            ))}
          </div>

          <div className="grid grid-cols-7 gap-1">
            {monthGrid.gridDays.map((day) => {
              const showEarningsDot = day.hasEarnings && (activeFilter === 'all' || activeFilter === 'earnings');
              const showEconomicDot = day.hasEconomic && (activeFilter === 'all' || activeFilter === 'economic');
              const isSelected = selectedDate === day.ymd;

              return (
                <button
                  key={day.ymd}
                  type="button"
                  onClick={() => {
                    setSelectedDate(day.ymd);
                    if (!day.inCurrentMonth) {
                      setCalendarMonth(day.date.getMonth());
                      setCalendarYear(day.date.getFullYear());
                    }
                      
                  }}
                  className={`h-9 rounded-md border text-center transition-colors ${
                    isSelected
                      ? isDark
                        ? 'bg-blue-600/40 border-blue-500'
                        : 'bg-blue-100 border-blue-500'
                      : isDark
                        ? 'bg-[#2A3150]/30 border-[#2A3150]/40 hover:border-[#2A3150]/70'
                        : 'bg-gray-50 border-gray-200 hover:border-gray-300'
                  }`}
                >
                  <div
                    className={`text-[11px] leading-4 font-semibold ${
                      isDark
                        ? day.inCurrentMonth
                          ? 'text-gray-200'
                          : 'text-gray-500/60'
                        : day.inCurrentMonth
                          ? 'text-gray-800'
                          : 'text-gray-400/70'
                    }`}
                  >
                    {day.dayNum}
                  </div>
                  <div className="mt-0.5 flex items-center justify-center gap-1">
                    {showEarningsDot && <div className="w-1.5 h-1.5 rounded-full bg-yellow-400" />}
                    {showEconomicDot && <div className="w-1.5 h-1.5 rounded-full bg-blue-400" />}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Selected Date Label */}
        <div className={`text-sm font-semibold ${isDark ? 'text-gray-300' : 'text-gray-700'}`}>
          {t('Selected Date:')} {formatDate(selectedDate)}
        </div>

        {/* Economic Section */}
        <div
          className={`p-3 rounded-lg border ${
            isDark
              ? 'bg-[#1A1F2E] border-[#2A3150]/60'
              : 'bg-white border-gray-200'
          }`}
        >
          <h4 className={`text-sm font-semibold mb-3 ${isDark ? 'text-white' : 'text-gray-900'}`}>
            {t('Economic Events')}
          </h4>

          {dayEconomic.length === 0 ? (
            <p className={`text-sm ${isDark ? 'text-gray-500' : 'text-gray-400'}`}>
              {t('No economic events on this date')}
            </p>
          ) : (
            <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
              {dayEconomic.map((econ, idx) => (
                <button
                  key={`economic-${idx}`}
                  type="button"
                  onClick={() => openEventSearch(getEconomicEventSearchQuery(econ))}
                  className={`w-full text-left p-3 rounded-lg transition-colors ${
                    isDark ? 'bg-[#0F1419] hover:bg-[#151B24]' : 'bg-gray-50 hover:bg-gray-100'
                  }`}
                >
                  <div className={`font-semibold text-sm ${isDark ? 'text-white' : 'text-gray-900'}`}>
                    {translateEventTitle(econ.title, i18n.language)}
                  </div>

                  <div className={`text-xs mt-1 ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
                    {t('Country')}: {getCountryName(econ.country, i18n.language)}
                  </div>

                  <div className="flex justify-between items-center mt-2">
                    <span className={`text-xs ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                      {formatDate(econ.event_date)}
                    </span>

                    <span
                      className={`text-xs font-medium px-2 py-1 rounded ${getImportanceBadgeColor(
                        econ.importance
                      )}`}
                    >
                      {t(econ.importance || '')} {t('Impact')}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Earnings Section */}
        <div
          className={`p-3 rounded-lg border ${
            isDark
              ? 'bg-[#1A1F2E] border-[#2A3150]/60'
              : 'bg-white border-gray-200'
          }`}
        >
          <h4 className={`text-sm font-semibold mb-3 ${isDark ? 'text-white' : 'text-gray-900'}`}>
            {t('Earnings Events')}
          </h4>

          {dayEarnings.length === 0 ? (
            <p className={`text-sm ${isDark ? 'text-gray-500' : 'text-gray-400'}`}>
              {t('No earnings events on this date')}
            </p>
          ) : (
            <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
              {dayEarnings.map((earning, idx) => (
                <button
                  key={`earning-${idx}`}
                  type="button"
                  onClick={() => openEventSearch(getEarningsEventSearchQuery(earning))}
                  className={`w-full text-left p-3 rounded-lg transition-colors ${
                    isDark ? 'bg-[#0F1419] hover:bg-[#151B24]' : 'bg-gray-50 hover:bg-gray-100'
                  }`}
                >
                  <div className={`font-semibold text-sm ${isDark ? 'text-white' : 'text-gray-900'}`}>
                    {getEarningsTitle(earning)}
                  </div>

                  <div className={`text-xs mt-1 ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
                    {t('EPS Est')}: ${formatEpsEstimate(earning.eps_estimate)}
                  </div>

                  <div className={`text-xs mt-2 ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                    {formatDate(earning.report_date)}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </DashboardCard>
  );
};

export default CalendarPanel;
