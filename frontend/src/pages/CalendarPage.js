import React, { useState, useEffect, useMemo, useCallback } from 'react';
import Calendar from 'react-calendar';
import { motion as Motion } from 'framer-motion';
import { useAuth } from '../context/AuthContext';
import { apiService } from '../services/api';
import './Calendar.css';
import {
    Newspaper,
    MessageSquare,
    ChevronDown,
    Check,
    Loader2,
    ExternalLink,
    Clock,
    ChevronUp,
    TrendingUp,
    Activity,
} from 'lucide-react';

const EVENT_TYPE_STYLES = {
    news: 'bg-teal-600/80',
    social: 'bg-purple-600/80',
    earnings: 'bg-amber-600/80',
    economic: 'bg-blue-600/80',
};

const getLocalDateString = (date) => {
    if (!date || Number.isNaN(date.getTime())) return '';
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
};

const getRelativeTime = (value) => {
    if (!value) return '';
    const date = value instanceof Date ? value : new Date(value);
    if (Number.isNaN(date.getTime())) return '';

    const diffMs = Date.now() - date.getTime();
    const isFuture = diffMs < 0;
    const absSec = Math.floor(Math.abs(diffMs) / 1000);
    if (absSec < 60) return isFuture ? 'soon' : 'just now';

    const absMin = Math.floor(absSec / 60);
    if (absMin < 60) return isFuture ? `in ${absMin}m` : `${absMin}m ago`;

    const absHr = Math.floor(absMin / 60);
    if (absHr < 24) return isFuture ? `in ${absHr}h` : `${absHr}h ago`;

    const absDay = Math.floor(absHr / 24);
    return isFuture ? `in ${absDay}d` : `${absDay}d ago`;
};

const parseAlphaVantageDate = (value) => {
    if (!value) return null;
    const normalized = String(value).replace(
        /(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})/,
        '$1-$2-$3T$4:$5:$6'
    );
    const parsed = new Date(normalized);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
};

const parseEventDate = (value) => {
    if (!value) return null;
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
};

const escapeRegExp = (value) => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

const normalizeTickerForNews = (ticker, market) => {
    if (!ticker) return [];
    const upper = ticker.toUpperCase();

    if (market === 'forex' && upper.includes('/')) {
        return upper.split('/').filter(Boolean);
    }

    return [upper];
};

const truncateWords = (text, wordCount = 20) => {
    if (!text) return '';
    const words = text.split(/\s+/);
    if (words.length <= wordCount) return text;
    return `${words.slice(0, wordCount).join(' ')}...`;
};

const EventTypeIcon = ({ type, className = 'h-3 w-3 flex-shrink-0' }) => {
    if (type === 'news') return <Newspaper className={className} />;
    if (type === 'social') return <MessageSquare className={className} />;
    if (type === 'earnings') return <TrendingUp className={className} />;
    return <Activity className={className} />;
};

const EventDetailsCard = ({ event }) => {
    const [isExpanded, setIsExpanded] = useState(false);
    const { type, headline, title, source, date, url, content, score, num_comments, author } = event;
    const isNews = type === 'news';
    const wordCount = content?.split(/\s+/).length || 0;
    const shouldTruncate = wordCount > 20;
    const eventTitle = headline || title || 'Market update';
    const titleClasses = 'text-base font-medium text-foreground transition-colors inline-flex items-center gap-1.5';

    return (
        <div className="p-4 mb-3 border rounded-lg border-border bg-card hover:bg-accent/50 transition-colors">
            <div className="flex flex-wrap items-start gap-2 mb-2">
                <div className="flex items-center gap-2 flex-1 min-w-0">
                    <EventTypeIcon
                        type={type}
                        className={`h-4 w-4 flex-shrink-0 ${isNews ? 'text-teal-400' : 'text-purple-400'}`}
                    />
                    <span className="text-sm font-semibold text-primary truncate" title={source}>
                        {source || (isNews ? 'News' : 'Social')}
                    </span>
                </div>
                <div className="flex items-center gap-2 flex-shrink-0">
                    <Clock className="h-3 w-3 text-muted-foreground" />
                    <span className="text-xs text-muted-foreground whitespace-nowrap">
                        {getRelativeTime(date)}
                    </span>
                    <span className="px-2 py-0.5 rounded-md text-xs font-semibold bg-green-500/20 text-green-500">
                        Relevant
                    </span>
                </div>
            </div>
            {!isNews && (score !== undefined || num_comments !== undefined || author) && (
                <div className="flex flex-wrap items-center gap-3 mb-2 text-xs text-muted-foreground">
                    {score !== undefined && <span>Score {score}</span>}
                    {num_comments !== undefined && <span>{num_comments} comments</span>}
                    {author && <span>by u/{author}</span>}
                </div>
            )}
            {url ? (
                <a href={url} target="_blank" rel="noopener noreferrer" className={`${titleClasses} hover:text-primary`}>
                    {eventTitle}
                    <ExternalLink className="h-3.5 w-3.5" />
                </a>
            ) : (
                <p className={titleClasses}>{eventTitle}</p>
            )}
            {content && (
                <div className="mt-2 text-sm text-muted-foreground leading-relaxed">
                    {isExpanded || !shouldTruncate ? content : truncateWords(content, 20)}
                    {shouldTruncate && (
                        <button
                            type="button"
                            onClick={() => setIsExpanded((current) => !current)}
                            className="inline-flex items-center gap-1 ml-2 text-primary hover:text-primary/80 font-medium transition-colors text-xs"
                        >
                            {isExpanded ? 'Show less' : 'Read more'}
                            {isExpanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                        </button>
                    )}
                </div>
            )}
        </div>
    );
};

const EarningsEventCard = ({ event }) => {
    const estimateNum = event.eps_estimate == null ? null : Number(event.eps_estimate);
    const actualNum = event.eps_actual == null ? null : Number(event.eps_actual);
    const hasEstimate = estimateNum !== null && !Number.isNaN(estimateNum);
    const hasActual = actualNum !== null && !Number.isNaN(actualNum);
    const resultClass =
        hasActual && hasEstimate && actualNum > estimateNum
            ? 'text-green-500'
            : hasActual && hasEstimate && actualNum < estimateNum
                ? 'text-red-500'
                : 'text-muted-foreground';

    return (
        <div className="p-4 mb-3 border rounded-lg border-border bg-card hover:bg-accent/50 transition-colors">
            <div className="flex items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2 min-w-0">
                    <TrendingUp className="h-4 w-4 text-amber-400 flex-shrink-0" />
                    <span className="text-sm font-semibold text-foreground">{event.symbol || 'N/A'}</span>
                    <span className="text-sm text-muted-foreground truncate">{event.company_name || '-'}</span>
                </div>
                <span className="text-xs text-muted-foreground whitespace-nowrap">{getRelativeTime(event.date)}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="text-muted-foreground">EPS</span>
                <span className="font-medium text-foreground">Est: {hasEstimate ? estimateNum.toFixed(2) : '-'}</span>
                <span className="text-muted-foreground">vs</span>
                {hasActual ? (
                    <span className={`font-semibold ${resultClass}`}>Actual: {actualNum.toFixed(2)}</span>
                ) : (
                    <span className="px-2 py-0.5 rounded-md text-xs font-semibold bg-blue-500/20 text-blue-400">
                        Upcoming
                    </span>
                )}
            </div>
        </div>
    );
};

const EconomicEventCard = ({ event }) => {
    const importance = String(event.importance || 'low').toLowerCase();
    const importanceClass =
        importance === 'high'
            ? 'bg-red-500/20 text-red-400'
            : importance === 'medium'
                ? 'bg-amber-500/20 text-amber-400'
                : 'bg-gray-500/20 text-gray-300';
    const previous = event.previous_value ?? event.previous;
    const forecast = event.forecast_value ?? event.forecast;
    const actual = event.actual_value ?? event.actual;
    const renderValue = (value) => (
        <span className={value == null ? 'text-muted-foreground' : 'text-foreground'}>
            {value == null ? '-' : value}
        </span>
    );

    return (
        <div className="p-4 mb-3 border rounded-lg border-border bg-card hover:bg-accent/50 transition-colors">
            <div className="flex items-start justify-between gap-2 mb-2">
                <div className="flex items-center gap-2 min-w-0">
                    <Activity className="h-4 w-4 text-blue-400 flex-shrink-0" />
                    <span className="text-sm font-semibold text-foreground truncate">{event.title || 'Economic Event'}</span>
                </div>
                <span className={`px-2 py-0.5 rounded-md text-xs font-semibold capitalize ${importanceClass} ${event.is_high_impact ? 'animate-pulse' : ''}`}>
                    {importance}
                </span>
            </div>
            <div className="flex items-center gap-2 text-xs text-muted-foreground mb-3">
                <span>{event.country || 'Global'}</span>
                <span>-</span>
                <span>{getRelativeTime(event.event_date || event.date)}</span>
            </div>
            <div className="grid grid-cols-3 gap-2 text-xs">
                <div>
                    <p className="text-muted-foreground mb-1">Previous</p>
                    {renderValue(previous)}
                </div>
                <div>
                    <p className="text-muted-foreground mb-1">Forecast</p>
                    {renderValue(forecast)}
                </div>
                <div>
                    <p className="text-muted-foreground mb-1">Actual</p>
                    {renderValue(actual)}
                </div>
            </div>
        </div>
    );
};

const FilterDropdown = ({ filters, setFilters }) => {
    const [isOpen, setIsOpen] = useState(false);
    const toggleOption = (option) => setFilters((current) => ({ ...current, [option]: !current[option] }));
    const options = [
        { key: 'news', label: 'News', marker: <span className="inline-block h-2 w-2 rounded-full bg-teal-500" /> },
        { key: 'social', label: 'Social', marker: <span className="inline-block h-2 w-2 rounded-full bg-purple-500" /> },
        { key: 'earnings', label: 'Earnings', marker: <TrendingUp className="h-3.5 w-3.5 text-amber-400" /> },
        { key: 'economic', label: 'Economic', marker: <Activity className="h-3.5 w-3.5 text-blue-400" /> },
    ];

    return (
        <div className="relative">
            <button
                type="button"
                onClick={() => setIsOpen((current) => !current)}
                className="flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-md border border-border bg-card hover:bg-accent"
            >
                <span>Filter Events</span>
                <ChevronDown className={`h-4 w-4 transition-transform ${isOpen ? 'rotate-180' : ''}`} />
            </button>
            {isOpen && (
                <div className="absolute right-0 mt-2 w-48 bg-card border border-border rounded-md shadow-lg z-10">
                    {options.map((option) => (
                        <button
                            key={option.key}
                            type="button"
                            onClick={() => toggleOption(option.key)}
                            className="flex w-full items-center justify-between px-4 py-2 text-sm cursor-pointer hover:bg-accent"
                        >
                            <span className="flex items-center gap-2">
                                {option.marker}
                                {option.label}
                            </span>
                            {filters[option.key] && <Check className="h-4 w-4 text-primary" />}
                        </button>
                    ))}
                </div>
            )}
        </div>
    );
};

export default function CalendarPage() {
    const { user } = useAuth();
    // Anonymous visitors share the demo 'guest' workspace.
    const workspaceUsername = user?.username || 'guest';
    const [preferenceAssets, setPreferenceAssets] = useState([]);
    const [preferenceEvents, setPreferenceEvents] = useState([]);
    const [financialEvents, setFinancialEvents] = useState([]);
    const [preferenceLoading, setPreferenceLoading] = useState(false);
    const [preferenceEventLoading, setPreferenceEventLoading] = useState(false);
    const [financialLoading, setFinancialLoading] = useState(false);
    const [eventError, setEventError] = useState('');
    const [selectedDate, setSelectedDate] = useState(new Date());
    const [filters, setFilters] = useState({ news: true, social: true, earnings: true, economic: true });

    useEffect(() => {
        let cancelled = false;

        if (!workspaceUsername) {
            setPreferenceAssets([]);
            setPreferenceLoading(false);
            return () => {
                cancelled = true;
            };
        }

        setPreferenceLoading(true);
        apiService.getUserPreferenceAssets(workspaceUsername)
            .then((res) => {
                if (!cancelled) {
                    setPreferenceAssets(Array.isArray(res?.assets) ? res.assets : []);
                }
            })
            .catch((error) => {
                console.error('Failed to fetch preference assets:', error);
                if (!cancelled) {
                    setPreferenceAssets([]);
                    setEventError('Could not load your saved asset preferences.');
                }
            })
            .finally(() => {
                if (!cancelled) setPreferenceLoading(false);
            });

        return () => {
            cancelled = true;
        };
    }, [workspaceUsername]);

    const isRelatedToPreferences = useCallback((item, assets) => {
        if (!assets || assets.length === 0) return false;
        const textToSearch = `${item.headline || item.title || ''} ${item.content || ''} ${item.source || ''}`.toLowerCase();

        return assets.some((asset) => {
            const terms = [asset.ticker, asset.name]
                .filter(Boolean)
                .map((term) => term.trim().toLowerCase())
                .filter((term) => term.length > 1);
            return terms.some((term) => {
                const pattern = new RegExp(`(^|\\W)${escapeRegExp(term)}($|\\W)`, 'i');
                return pattern.test(textToSearch);
            });
        });
    }, []);

    useEffect(() => {
        let cancelled = false;

        if (preferenceAssets.length === 0) {
            setPreferenceEvents([]);
            setPreferenceEventLoading(false);
            return () => {
                cancelled = true;
            };
        }

        const fetchPreferenceEvents = async () => {
            setPreferenceEventLoading(true);
            try {
                const tickersByMarket = preferenceAssets.reduce((acc, asset) => {
                    const market = asset.category || 'crypto';
                    if (!acc[market]) acc[market] = [];
                    acc[market].push(...normalizeTickerForNews(asset.ticker, market));
                    return acc;
                }, {});

                Object.keys(tickersByMarket).forEach((marketKey) => {
                    tickersByMarket[marketKey] = Array.from(new Set(tickersByMarket[marketKey]));
                });

                const newsPromises = Object.entries(tickersByMarket)
                    .filter(([, tickers]) => tickers.length > 0)
                    .map(([market, tickers]) =>
                        apiService.makeRequest(
                            `/news/sentiment?tickers=${encodeURIComponent(tickers.join(','))}&limit=100&sort=LATEST&market=${encodeURIComponent(market)}`,
                            { method: 'GET' },
                            '/api'
                        )
                    );
                const newsResults = await Promise.all(newsPromises);
                const allNews = newsResults.flatMap((res) => {
                    if (!res || !res.success || !Array.isArray(res.items)) return [];
                    return res.items;
                });
                const newsData = allNews
                    .map((item) => {
                        const date = parseAlphaVantageDate(item.time_published);
                        if (!date) return null;
                        return {
                            type: 'news',
                            id: `news-${item.url || item.title}`,
                            headline: item.title,
                            source: item.source,
                            date,
                            url: item.url,
                            content: item.summary,
                        };
                    })
                    .filter(Boolean);

                const subreddits = ['CryptoCurrency', 'stocks', 'Forex', 'wallstreetbets'];
                const socialPromises = subreddits.map((sub) => apiService.getSocialRedditData(sub, 'hot', 50, 'month'));
                const socialResults = await Promise.all(socialPromises);
                const allPosts = socialResults.flatMap((res) => {
                    if (!res || !res.success) return [];
                    return res.posts || res.data || [];
                });
                const socialData = allPosts
                    .map((post) => {
                        const createdUtc = Number(post.created_utc);
                        if (Number.isNaN(createdUtc)) return null;
                        return {
                            type: 'social',
                            id: `social-${post.id || post.permalink || post.title}`,
                            title: post.title,
                            content: post.selftext,
                            source: `r/${post.subreddit}`,
                            date: new Date(createdUtc * 1000),
                            url: post.permalink
                                ? (post.permalink.startsWith('http') ? post.permalink : `https://reddit.com${post.permalink}`)
                                : null,
                            score: post.score,
                            num_comments: post.num_comments,
                            author: post.author,
                        };
                    })
                    .filter(Boolean);

                const combined = [...newsData, ...socialData];
                const unique = Array.from(new Map(combined.map((event) => [event.id, event])).values());
                const relevantEvents = unique.filter((event) => isRelatedToPreferences(event, preferenceAssets));
                if (!cancelled) setPreferenceEvents(relevantEvents);
            } catch (error) {
                console.error('Failed to fetch preference calendar events:', error);
                if (!cancelled) {
                    setPreferenceEvents([]);
                    setEventError('Could not load preference-based news and social events.');
                }
            } finally {
                if (!cancelled) setPreferenceEventLoading(false);
            }
        };

        fetchPreferenceEvents();

        return () => {
            cancelled = true;
        };
    }, [preferenceAssets, isRelatedToPreferences]);

    useEffect(() => {
        let cancelled = false;

        if (!workspaceUsername) {
            setFinancialEvents([]);
            setFinancialLoading(false);
            return () => {
                cancelled = true;
            };
        }

        const fetchFinancialEvents = async () => {
            setFinancialLoading(true);
            try {
                const today = new Date();
                const future = new Date();
                future.setDate(today.getDate() + 60);
                const result = await apiService.getCalendarEvents(
                    getLocalDateString(today),
                    getLocalDateString(future),
                    ['earnings', 'economic']
                );

                if (!cancelled && result?.success && Array.isArray(result.events)) {
                    const mapped = result.events
                        .map((event) => {
                            const sourceDate = event.event_type === 'earnings' ? event.report_date : event.event_date;
                            const date = parseEventDate(sourceDate);
                            if (!date) return null;
                            return {
                                ...event,
                                id: `${event.event_type}-${event.id ?? event.event_id ?? sourceDate}`,
                                date,
                                type: event.event_type,
                            };
                        })
                        .filter(Boolean);
                    setFinancialEvents(mapped);
                }
            } catch (error) {
                console.error('Failed to fetch financial calendar events:', error);
                if (!cancelled) {
                    setFinancialEvents([]);
                    setEventError('Could not load earnings and economic calendar events.');
                }
            } finally {
                if (!cancelled) setFinancialLoading(false);
            }
        };

        fetchFinancialEvents();

        return () => {
            cancelled = true;
        };
    }, [workspaceUsername]);

    const events = useMemo(() => {
        const combined = [...preferenceEvents, ...financialEvents];
        return Array.from(new Map(combined.map((event) => [event.id, event])).values());
    }, [preferenceEvents, financialEvents]);

    const eventsByDate = useMemo(() => {
        const grouped = {};
        events
            .filter((event) => filters[event.type])
            .forEach((event) => {
                if (!event.date || Number.isNaN(event.date.getTime())) return;
                const eventDate = getLocalDateString(event.date);
                if (!grouped[eventDate]) grouped[eventDate] = [];
                grouped[eventDate].push(event);
            });

        Object.values(grouped).forEach((dayEvents) => {
            dayEvents.sort((a, b) => a.date - b.date);
        });

        return grouped;
    }, [events, filters]);

    const tileContent = ({ date, view }) => {
        if (view !== 'month') return null;

        const dateString = getLocalDateString(date);
        const dayEvents = eventsByDate[dateString];
        if (!dayEvents || dayEvents.length === 0) return null;

        const eventsToShow = ['news', 'social', 'earnings', 'economic']
            .map((type) => dayEvents.find((event) => event.type === type))
            .filter(Boolean);
        const remainingCount = dayEvents.length - eventsToShow.length;

        return (
            <div className="event-list">
                {eventsToShow.map((event) => (
                    <div key={event.id} className={`event-item ${EVENT_TYPE_STYLES[event.type] || 'bg-slate-600/80'}`}>
                        <EventTypeIcon type={event.type} />
                        <span className="truncate">
                            {event.headline || event.title || event.symbol || event.company_name || 'Event'}
                        </span>
                    </div>
                ))}
                {remainingCount > 0 && <div className="event-indicator">+ {remainingCount} more</div>}
            </div>
        );
    };

    const selectedDateEvents = eventsByDate[getLocalDateString(selectedDate)] || [];
    const loading = preferenceLoading || preferenceEventLoading || financialLoading;
    const hasAnyEvents = events.length > 0;
    const showPreferenceEmpty = !loading && preferenceAssets.length === 0;

    const portfolioEarningsEvents = useMemo(() => {
        const tickers = new Set(
            preferenceAssets
                .map((asset) => asset.ticker?.toUpperCase())
                .filter(Boolean)
        );
        return financialEvents
            .filter((event) => event.type === 'earnings' && tickers.has(event.symbol?.toUpperCase()))
            .sort((a, b) => a.date - b.date)
            .slice(0, 10);
    }, [financialEvents, preferenceAssets]);

    return (
        <Motion.div
            className="max-w-[1350px] mx-auto w-full px-4 pt-12"
            initial={{ opacity: 0, y: -20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8 }}
        >
            <div className="flex flex-col gap-4 md:flex-row md:items-center justify-between mb-6">
                <div>
                    <h1 className="text-2xl sm:text-3xl font-bold text-foreground">Events Calendar</h1>
                    <p className="text-muted-foreground mt-1">
                        Displaying market conversations and upcoming financial calendar events.
                    </p>
                </div>
                <FilterDropdown filters={filters} setFilters={setFilters} />
            </div>

            {eventError && (
                <div className="mb-4 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-700 dark:text-amber-300">
                    {eventError}
                </div>
            )}

            {loading ? (
                <div className="flex justify-center items-center h-96 rounded-lg border border-border bg-card">
                    <Loader2 className="h-8 w-8 animate-spin text-primary" />
                    <span className="ml-4 text-muted-foreground">Fetching relevant events...</span>
                </div>
            ) : !hasAnyEvents && showPreferenceEmpty ? (
                <div className="text-center py-16 bg-card border border-border rounded-lg">
                    <h3 className="text-lg font-semibold text-foreground">No Preferences Found</h3>
                    <p className="text-muted-foreground mt-2">
                        Please set your preferred assets in your profile to see relevant news, social posts, and portfolio earnings.
                    </p>
                </div>
            ) : !hasAnyEvents ? (
                <div className="text-center py-16 bg-card border border-border rounded-lg">
                    <h3 className="text-lg font-semibold text-foreground">No Calendar Events</h3>
                    <p className="text-muted-foreground mt-2">
                        There are no matching news, social, earnings, or economic events in the current range.
                    </p>
                </div>
            ) : (
                <>
                    {showPreferenceEmpty && (
                        <div className="mb-4 rounded-lg border border-border bg-card px-4 py-3 text-sm text-muted-foreground">
                            Add preferred assets in your profile to personalize the news, social, and portfolio earnings sections.
                        </div>
                    )}
                    <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
                        <div className="lg:col-span-2">
                            <Calendar
                                onChange={setSelectedDate}
                                value={selectedDate}
                                tileContent={tileContent}
                                className="text-foreground"
                                locale="en-US"
                            />
                        </div>
                        <div className="lg:col-span-1">
                            <h2 className="text-xl font-bold text-foreground mb-4">
                                Events for {selectedDate.toLocaleDateString('en-US', { month: 'long', day: 'numeric' })}
                            </h2>
                            <div className="max-h-[600px] overflow-y-auto pr-2">
                                {selectedDateEvents.length > 0 ? (
                                    selectedDateEvents.map((event) => {
                                        if (event.type === 'earnings') {
                                            return <EarningsEventCard key={event.id} event={event} />;
                                        }
                                        if (event.type === 'economic') {
                                            return <EconomicEventCard key={event.id} event={event} />;
                                        }
                                        return <EventDetailsCard key={event.id} event={event} />;
                                    })
                                ) : (
                                    <div className="rounded-lg border border-border bg-card px-4 py-6 text-sm text-muted-foreground">
                                        No relevant events for this day.
                                    </div>
                                )}
                            </div>
                        </div>
                    </div>
                </>
            )}

            {!loading && preferenceAssets.length > 0 && (
                <section className="mt-8 border border-border rounded-lg bg-card p-5">
                    <h2 className="text-xl font-bold text-foreground mb-4">Upcoming Events for Your Portfolio</h2>
                    {portfolioEarningsEvents.length === 0 ? (
                        <p className="text-sm text-muted-foreground">
                            No upcoming earnings for your holdings in the next 60 days.
                        </p>
                    ) : (
                        <div className="space-y-2">
                            {portfolioEarningsEvents.map((event) => (
                                <div key={`portfolio-${event.id}`} className="flex flex-wrap items-center gap-2 text-sm border border-border rounded-md p-3">
                                    <span className="px-2 py-0.5 rounded-md text-xs font-semibold bg-amber-500/20 text-amber-400">
                                        {event.symbol || 'N/A'}
                                    </span>
                                    <span className="text-foreground font-medium">{event.company_name || '-'}</span>
                                    <span className="text-muted-foreground">{event.date?.toLocaleDateString('en-US')}</span>
                                    <span className="ml-auto px-2 py-0.5 rounded-md text-xs font-semibold bg-muted text-foreground">
                                        EPS Est: {event.eps_estimate == null ? '-' : event.eps_estimate}
                                    </span>
                                </div>
                            ))}
                        </div>
                    )}
                </section>
            )}
        </Motion.div>
    );
}
